import json
import math
import os
import sqlite3
import secrets
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import Blueprint, current_app, jsonify, render_template, request, Response

load_dotenv()

monitoring_bp = Blueprint("distributed_monitoring", __name__)

DEFAULT_DB = Path(__file__).resolve().parent / "instance" / "distributed_monitoring.db"


def _db_path():
    configured = os.getenv("MONITORING_DB_PATH")
    path = Path(configured).expanduser() if configured else DEFAULT_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect():
    conn = sqlite3.connect(str(_db_path()), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_monitoring_db():
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS devices (
                device_id TEXT PRIMARY KEY,
                hostname TEXT NOT NULL,
                os_name TEXT NOT NULL,
                os_version TEXT,
                cpu_percent REAL NOT NULL,
                memory_percent REAL NOT NULL,
                disk_percent REAL NOT NULL,
                disk_path TEXT,
                uptime_seconds REAL,
                processes_json TEXT NOT NULL DEFAULT '[]',
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS metric_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                collected_at TEXT NOT NULL,
                cpu_percent REAL NOT NULL,
                memory_percent REAL NOT NULL,
                disk_percent REAL NOT NULL,
                FOREIGN KEY(device_id) REFERENCES devices(device_id)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_metric_history_device_time
            ON metric_history(device_id, collected_at)
        """)
        conn.commit()


def _constant_time_equal(a, b):
    return bool(
        a and b
        and secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
    )


def _agent_authorized():
    expected = os.getenv("AGENT_TOKEN", "")
    auth_header = request.headers.get("Authorization", "").split()
    supplied = (
        auth_header[1]
        if len(auth_header) == 2 and auth_header[0].lower() == "bearer"
        else ""
    )
    return _constant_time_equal(supplied, expected)


def _dashboard_authorized():
    expected_user = os.getenv("DASHBOARD_USER", "")
    expected_password = os.getenv("DASHBOARD_PASSWORD", "")
    auth = request.authorization
    if not expected_user or not expected_password or not auth:
        return False
    return (
        _constant_time_equal(auth.username, expected_user)
        and _constant_time_equal(auth.password, expected_password)
    )


def dashboard_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not os.getenv("DASHBOARD_USER") or not os.getenv("DASHBOARD_PASSWORD"):
            return jsonify({
                "error": "Dashboard credentials are not configured. Set DASHBOARD_USER and DASHBOARD_PASSWORD."
            }), 503
        if not _dashboard_authorized():
            return Response(
                "Authentication required",
                401,
                {"WWW-Authenticate": 'Basic realm="Device Monitoring Dashboard"'}
            )
        return fn(*args, **kwargs)
    return wrapper


def _valid_percent(value):
    try:
        number = float(value)
        return math.isfinite(number) and 0 <= number <= 100
    except (TypeError, ValueError):
        return False


@monitoring_bp.route("/api/agent/metrics", methods=["POST"])
def receive_metrics():
    if not os.getenv("AGENT_TOKEN"):
        return jsonify({"error": "Server AGENT_TOKEN is not configured"}), 503
    if not _agent_authorized():
        return jsonify({"error": "Unauthorized agent"}), 401

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Expected a JSON object"}), 400

    required = ["device_id", "hostname", "os_name", "cpu_percent",
                "memory_percent", "disk_percent"]
    missing = [key for key in required if key not in data]
    if missing:
        return jsonify({"error": "Missing fields", "fields": missing}), 400

    device_id = str(data["device_id"]).strip()
    hostname = str(data["hostname"]).strip()[:255]
    os_name = str(data["os_name"]).strip()[:80]

    if not device_id or len(device_id) > 100 or not hostname or not os_name:
        return jsonify({"error": "Invalid device identity"}), 400

    for key in ("cpu_percent", "memory_percent", "disk_percent"):
        if not _valid_percent(data[key]):
            return jsonify({"error": f"{key} must be between 0 and 100"}), 400

    try:
        uptime = float(data.get("uptime_seconds", 0))
        if not math.isfinite(uptime) or uptime < 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"error": "uptime_seconds must be a non-negative number"}), 400

    processes = data.get("top_processes", [])
    if not isinstance(processes, list):
        return jsonify({"error": "top_processes must be a list"}), 400
    # Keep only a small, non-sensitive subset. Never accept command-line arguments.
    safe_processes = []
    for item in processes[:10]:
        if not isinstance(item, dict):
            continue
        try:
            process_memory = float(item.get("memory_percent", 0) or 0)
            process_cpu = float(item.get("cpu_percent", 0) or 0)
        except (TypeError, ValueError):
            return jsonify({"error": "Process resource percentages must be numeric"}), 400
        if not all(
            math.isfinite(value) and 0 <= value <= 100
            for value in (process_memory, process_cpu)
        ):
            return jsonify({"error": "Process resource percentages must be between 0 and 100"}), 400
        safe_processes.append({
            "name": str(item.get("name", "unknown"))[:120],
            "pid": int(item.get("pid", 0)) if str(item.get("pid", "0")).isdigit() else 0,
            "memory_percent": round(process_memory, 2),
            "cpu_percent": round(process_cpu, 2)
        })

    now = datetime.now(timezone.utc).isoformat()
    cpu = round(float(data["cpu_percent"]), 2)
    memory = round(float(data["memory_percent"]), 2)
    disk = round(float(data["disk_percent"]), 2)
    disk_path = str(data.get("disk_path", ""))[:120]
    os_version = str(data.get("os_version", ""))[:120]

    try:
        with _connect() as conn:
            conn.execute("""
                INSERT INTO devices (
                    device_id, hostname, os_name, os_version,
                    cpu_percent, memory_percent, disk_percent,
                    disk_path, uptime_seconds, processes_json,
                    first_seen, last_seen
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(device_id) DO UPDATE SET
                    hostname=excluded.hostname,
                    os_name=excluded.os_name,
                    os_version=excluded.os_version,
                    cpu_percent=excluded.cpu_percent,
                    memory_percent=excluded.memory_percent,
                    disk_percent=excluded.disk_percent,
                    disk_path=excluded.disk_path,
                    uptime_seconds=excluded.uptime_seconds,
                    processes_json=excluded.processes_json,
                    last_seen=excluded.last_seen
            """, (
                device_id, hostname, os_name, os_version,
                cpu, memory, disk, disk_path, uptime,
                json.dumps(safe_processes), now, now
            ))
            conn.execute("""
                INSERT INTO metric_history
                (device_id, collected_at, cpu_percent, memory_percent, disk_percent)
                VALUES (?, ?, ?, ?, ?)
            """, (device_id, now, cpu, memory, disk))
            # Keep the most recent 24 hours of history.
            conn.execute("""
                DELETE FROM metric_history
                WHERE collected_at < datetime('now', '-1 day')
            """)
            conn.commit()
    except sqlite3.Error:
        current_app.logger.exception("Could not store incoming device metrics")
        return jsonify({"error": "Could not store metrics"}), 500

    return jsonify({"status": "accepted", "device_id": device_id, "received_at": now}), 202


@monitoring_bp.route("/api/devices", methods=["GET"])
@dashboard_required
def list_devices():
    now = datetime.now(timezone.utc)
    with _connect() as conn:
        rows = conn.execute("""
            SELECT device_id, hostname, os_name, os_version,
                   cpu_percent, memory_percent, disk_percent,
                   disk_path, uptime_seconds, first_seen, last_seen,
                   processes_json
            FROM devices ORDER BY hostname COLLATE NOCASE
        """).fetchall()

    result = []
    for row in rows:
        item = dict(row)
        try:
            last_seen = datetime.fromisoformat(item["last_seen"])
            age = (now - last_seen).total_seconds()
        except (TypeError, ValueError):
            age = 999999
        item["online"] = age <= 20
        item["seconds_since_seen"] = max(0, round(age, 1))
        item["top_processes"] = json.loads(item.pop("processes_json") or "[]")
        result.append(item)
    return jsonify(result)


@monitoring_bp.route("/api/devices/<device_id>/history", methods=["GET"])
@dashboard_required
def device_history(device_id):
    try:
        limit = min(max(int(request.args.get("limit", 120)), 1), 500)
    except ValueError:
        limit = 120

    with _connect() as conn:
        rows = conn.execute("""
            SELECT collected_at, cpu_percent, memory_percent, disk_percent
            FROM metric_history
            WHERE device_id = ?
            ORDER BY id DESC LIMIT ?
        """, (device_id, limit)).fetchall()

    return jsonify([dict(row) for row in reversed(rows)])


@monitoring_bp.route("/devices", methods=["GET"])
@dashboard_required
def devices_dashboard():
    return render_template("distributed_devices.html")


@monitoring_bp.record_once
def _initialize_database(state):
    init_monitoring_db()
