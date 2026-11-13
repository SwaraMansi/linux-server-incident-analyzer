#!/usr/bin/env python3
"""Linux Server Health Monitor & Incident Analyzer - one-day MVP."""
import argparse, json, os, re, shutil, socket, subprocess
from datetime import datetime, timezone
from pathlib import Path

try:
    import psutil
except ImportError:
    raise SystemExit("Missing dependency. Run: python3 -m pip install -r requirements.txt")

ERROR_PATTERNS = [
    ("CRITICAL", re.compile(r"kernel panic|out of memory|oom-killer|segmentation fault", re.I)),
    ("HIGH", re.compile(r"error|failed|failure|exception|timed out|timeout", re.I)),
    ("MEDIUM", re.compile(r"warning|deprecated", re.I)),
]

def read_log(path, max_lines=5000):
    p = Path(path)
    if not p.exists() or not p.is_file():
        return [], f"Log file not found: {path}"
    try:
        lines = p.read_text(errors="replace").splitlines()[-max_lines:]
        return lines, None
    except PermissionError:
        return [], f"Permission denied reading: {path}"
    except OSError as exc:
        return [], f"Could not read {path}: {exc}"

def analyze_logs(paths):
    findings, errors = [], []
    for path in paths:
        lines, error = read_log(path)
        if error:
            errors.append(error)
            continue
        for number, line in enumerate(lines, start=1):
            for severity, pattern in ERROR_PATTERNS:
                if pattern.search(line):
                    findings.append({
                        "severity": severity, "file": str(path),
                        "line_in_scanned_window": number, "message": line[:300]
                    })
                    break
    return findings, errors

def main():
    parser = argparse.ArgumentParser(description="Collect Linux health metrics and inspect logs.")
    parser.add_argument("--log", action="append", default=[], help="Log file to inspect; repeat as needed")
    parser.add_argument("--cpu-threshold", type=float, default=85)
    parser.add_argument("--memory-threshold", type=float, default=85)
    parser.add_argument("--disk-threshold", type=float, default=90)
    parser.add_argument("--output", default="reports")
    parser.add_argument("--top", type=int, default=5)
    args = parser.parse_args()

    cpu = psutil.cpu_percent(interval=1)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    boot = datetime.fromtimestamp(psutil.boot_time(), timezone.utc).isoformat()
    processes = []
    for p in psutil.process_iter(["pid", "name", "username", "memory_percent", "cpu_percent"]):
        try:
            processes.append(p.info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    processes.sort(key=lambda x: (x.get("memory_percent") or 0), reverse=True)

    checks = []
    def check(name, value, threshold, unit="%"):
        status = "WARNING" if value >= threshold else "OK"
        checks.append({"name": name, "value": round(value, 2), "unit": unit,
                       "threshold": threshold, "status": status})
    check("CPU utilization", cpu, args.cpu_threshold)
    check("Memory utilization", mem.percent, args.memory_threshold)
    check("Root disk utilization", disk.percent, args.disk_threshold)

    log_findings, log_errors = analyze_logs(args.log)
    incidents = []
    for item in checks:
        if item["status"] == "WARNING":
            incidents.append({
                "severity": "HIGH", "source": "system_metrics",
                "issue": f'{item["name"]} is {item["value"]}{item["unit"]} '
                         f'(configured threshold: {item["threshold"]}{item["unit"]})',
                "suggested_next_step": "Inspect processes, workload, logs and recent system changes."
            })
    for finding in log_findings:
        incidents.append({
            "severity": finding["severity"], "source": finding["file"],
            "issue": finding["message"],
            "suggested_next_step": "Inspect surrounding log entries and correlate with service and deployment events."
        })

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "hostname": socket.gethostname(),
        "platform": os.uname().sysname if hasattr(os, "uname") else os.name,
        "boot_time_utc": boot,
        "metrics": {
            "cpu_percent": cpu,
            "memory_percent": mem.percent,
            "memory_available_mb": round(mem.available / (1024**2), 1),
            "root_disk_percent": disk.percent,
            "root_disk_free_gb": round(disk.free / (1024**3), 2)
        },
        "checks": checks,
        "top_processes_by_memory": processes[:args.top],
        "log_findings": log_findings,
        "log_read_errors": log_errors,
        "incidents": incidents,
        "overall_status": "WARNING" if incidents else "HEALTHY"
    }

    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    filename = outdir / f"health_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    filename.write_text(json.dumps(report, indent=2))
    print(f"Host: {report['hostname']}")
    print(f"CPU: {cpu:.1f}% | Memory: {mem.percent:.1f}% | Root disk: {disk.percent:.1f}%")
    print(f"Overall status: {report['overall_status']}")
    print(f"Incidents detected: {len(incidents)}")
    print(f"Report saved: {filename}")
    if log_errors:
        print("Log access notes:")
        for error in log_errors: print(f" - {error}")

if __name__ == "__main__":
    main()
