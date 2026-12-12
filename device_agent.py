import ipaddress
import json
import os
import platform
import socket
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import psutil
import requests
from dotenv import load_dotenv

load_dotenv()

SERVER_URL = os.getenv("MONITORING_SERVER_URL", "").rstrip("/") + "/api/agent/metrics"
AGENT_TOKEN = os.getenv("AGENT_TOKEN", "")
INTERVAL = max(5, int(os.getenv("AGENT_INTERVAL_SECONDS", "5")))
AGENT_NAME = os.getenv("AGENT_NAME", "").strip()
ALLOW_INSECURE_LAN_HTTP = os.getenv(
    "ALLOW_INSECURE_LAN_HTTP", ""
).strip().lower() in {"1", "true", "yes"}
DEVICE_ID_FILE = Path(
    os.getenv("DEVICE_ID_FILE", str(Path.home() / ".linux_server_monitor_device_id"))
).expanduser()

PRIVATE_IPV4_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)


def validate_server_url(server_url, allow_insecure_lan_http=False):
    parsed = urlsplit(server_url)
    if parsed.scheme == "https" and parsed.hostname:
        return
    if parsed.scheme != "http" or not parsed.hostname:
        raise ValueError("Set MONITORING_SERVER_URL to a valid HTTP or HTTPS base URL.")

    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1"}:
        return

    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None

    if (
        allow_insecure_lan_http
        and isinstance(address, ipaddress.IPv4Address)
        and any(address in network for network in PRIVATE_IPV4_NETWORKS)
    ):
        return

    raise ValueError(
        "Use HTTPS for remote monitoring. For trusted RFC1918 LAN testing only, "
        "set ALLOW_INSECURE_LAN_HTTP=1; public HTTP targets remain blocked."
    )


def get_device_id():
    """Persist the device UUID so restarts do not create duplicate devices."""
    try:
        DEVICE_ID_FILE.parent.mkdir(parents=True, exist_ok=True)
        if DEVICE_ID_FILE.exists():
            existing = DEVICE_ID_FILE.read_text(encoding="utf-8").strip()
            if existing:
                return existing
        new_id = str(uuid.uuid4())
        DEVICE_ID_FILE.write_text(new_id, encoding="utf-8")
        return new_id
    except OSError as exc:
        raise SystemExit(f"Cannot read/write device ID file: {exc}")


def get_disk_usage():
    """Use the Windows system drive on Windows and root filesystem on Linux."""
    if platform.system().lower() == "windows":
        drive = os.getenv("SystemDrive", "C:")
        path = drive + "\\"
    else:
        path = "/"
    usage = psutil.disk_usage(path)
    return path, usage


def collect_top_processes(limit=5):
    """Collect process names and resource percentages; no command lines or usernames."""
    processes = []
    for proc in psutil.process_iter(["pid", "name", "memory_percent"]):
        try:
            info = proc.info
            processes.append({
                "pid": info.get("pid", 0),
                "name": info.get("name") or "unknown",
                "memory_percent": round(float(info.get("memory_percent") or 0), 2),
                # Per-process CPU is intentionally omitted in this lightweight agent:
                # the first psutil CPU sample is not meaningful without a prior sample.
                "cpu_percent": 0
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    processes.sort(key=lambda item: item["memory_percent"], reverse=True)
    return processes[:limit]


def collect_metrics(device_id):
    disk_path, disk = get_disk_usage()
    memory = psutil.virtual_memory()
    return {
        "device_id": device_id,
        "hostname": AGENT_NAME or socket.gethostname(),
        "os_name": platform.system(),
        "os_version": platform.release(),
        "cpu_percent": psutil.cpu_percent(interval=0.2),
        "memory_percent": memory.percent,
        "disk_percent": disk.percent,
        "disk_path": disk_path,
        "uptime_seconds": max(0, time.time() - psutil.boot_time()),
        "top_processes": collect_top_processes()
    }


def main():
    if not AGENT_TOKEN:
        raise SystemExit("Set AGENT_TOKEN in the agent .env file.")
    if not SERVER_URL.endswith("/api/agent/metrics"):
        raise SystemExit("Set MONITORING_SERVER_URL to the base URL, e.g. https://your-domain.com")
    try:
        validate_server_url(SERVER_URL, ALLOW_INSECURE_LAN_HTTP)
    except ValueError as exc:
        raise SystemExit(str(exc))

    device_id = get_device_id()
    session = requests.Session()
    headers = {"Authorization": f"Bearer {AGENT_TOKEN}"}

    print(f"Starting monitoring agent for {AGENT_NAME or socket.gethostname()}")
    print(f"Device ID: {device_id}")
    print(f"Sending metrics to: {SERVER_URL}")
    print(f"Collection interval: {INTERVAL} seconds. Press Ctrl+C to stop.")

    while True:
        started = time.monotonic()
        try:
            payload = collect_metrics(device_id)
            response = session.post(
                SERVER_URL,
                json=payload,
                headers=headers,
                timeout=8
            )
            if response.status_code == 202:
                print(
                    f"Sent | CPU {payload['cpu_percent']:.1f}% | "
                    f"RAM {payload['memory_percent']:.1f}% | "
                    f"Disk {payload['disk_percent']:.1f}%"
                )
            else:
                print(f"Server returned {response.status_code}: {response.text[:300]}")
        except requests.RequestException as exc:
            print(f"Network error: {exc}")
        except (psutil.Error, OSError, ValueError) as exc:
            print(f"Metric collection error: {exc}")

        elapsed = time.monotonic() - started
        time.sleep(max(0, INTERVAL - elapsed))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nMonitoring agent stopped.")
