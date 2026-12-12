
import os
import re
import psutil
import socket
from datetime import datetime
from flask import Flask, render_template_string

app = Flask(__name__)

from distributed_monitoring import monitoring_bp

app.register_blueprint(monitoring_bp)

LOG_FILE = "sample_app.log"

# Dashboard interface
DASHBOARD = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="refresh" content="15">
    <title>Linux Server Health Monitor</title>

    <style>
        * {
            box-sizing: border-box;
        }

        body {
            margin: 0;
            font-family: Arial, sans-serif;
            background: #0f172a;
            color: #e2e8f0;
        }

        header {
            background: #1e293b;
            padding: 24px 6%;
            border-bottom: 1px solid #334155;
        }

        header h1 {
            margin: 0;
            font-size: 26px;
        }

        header p {
            color: #94a3b8;
            margin-bottom: 0;
        }

        main {
            max-width: 1200px;
            margin: auto;
            padding: 30px 20px;
        }

        .status {
            background: #1e293b;
            padding: 18px;
            border-radius: 10px;
            margin-bottom: 24px;
            border-left: 5px solid #22c55e;
        }

        .metrics {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
            gap: 18px;
        }

        .card {
            background: #1e293b;
            padding: 22px;
            border-radius: 12px;
            border: 1px solid #334155;
        }

        .card h3 {
            color: #94a3b8;
            font-size: 14px;
            font-weight: normal;
        }

        .value {
            font-size: 30px;
            font-weight: bold;
            margin: 12px 0;
        }

        .bar {
            height: 8px;
            background: #334155;
            border-radius: 10px;
            overflow: hidden;
        }

        .fill {
            height: 100%;
            background: #38bdf8;
        }

        section {
            margin-top: 30px;
        }

        section h2 {
            font-size: 20px;
        }

        .incident {
            background: #1e293b;
            border: 1px solid #334155;
            padding: 16px;
            margin-bottom: 12px;
            border-radius: 9px;
        }

        .HIGH {
            border-left: 5px solid #ef4444;
        }

        .MEDIUM {
            border-left: 5px solid #f59e0b;
        }

        .LOW {
            border-left: 5px solid #22c55e;
        }

        .severity {
            font-weight: bold;
            font-size: 12px;
        }

        .footer {
            text-align: center;
            color: #64748b;
            padding: 30px;
            font-size: 13px;
        }

        .muted {
            color: #94a3b8;
        }
    </style>
</head>

<body>

<header>
    <h1>Linux Server Health Monitor</h1>
    <p>Real-time server monitoring and incident analysis dashboard</p>
</header>

<main>

    <div class="status">
        <strong>Server Status: {{ status }}</strong>
        <p class="muted">
            Hostname: {{ hostname }} |
            Last updated: {{ updated }}
        </p>
    </div>

    <div class="metrics">

        <div class="card">
            <h3>CPU Usage</h3>
            <div class="value">{{ cpu }}%</div>
            <div class="bar">
                <div class="fill" style="width: {{ cpu }}%"></div>
            </div>
        </div>

        <div class="card">
            <h3>Memory Usage</h3>
            <div class="value">{{ memory }}%</div>
            <div class="bar">
                <div class="fill" style="width: {{ memory }}%"></div>
            </div>
        </div>

        <div class="card">
            <h3>Disk Usage</h3>
            <div class="value">{{ disk }}%</div>
            <div class="bar">
                <div class="fill" style="width: {{ disk }}%"></div>
            </div>
        </div>

        <div class="card">
            <h3>Detected Incidents</h3>
            <div class="value">{{ incident_count }}</div>
            <p class="muted">From analyzed application logs</p>
        </div>

    </div>

    <section>
        <h2>Incident Analysis</h2>

        {% if incidents %}
            {% for incident in incidents %}
                <div class="incident {{ incident.severity }}">
                    <div class="severity">{{ incident.severity }}</div>
                    <p>{{ incident.message }}</p>
                </div>
            {% endfor %}
        {% else %}
            <div class="incident LOW">
                No incidents detected in the analyzed logs.
            </div>
        {% endif %}
    </section>

    <section>
        <h2>Monitoring Information</h2>
        <div class="card">
            <p>Server hostname: {{ hostname }}</p>
            <p>Server uptime: {{ uptime }}</p>
            <p>Monitoring interval: 15 seconds</p>
            <p>Log source: {{ log_file }}</p>
        </div>
    </section>

</main>

<div class="footer">
    Linux Server Health Monitoring & Incident Analyzer |
    Built using Python, Flask, Linux and AWS EC2
</div>

</body>
</html>
"""


def analyze_logs():
    incidents = []

    if not os.path.exists(LOG_FILE):
        return incidents

    with open(LOG_FILE, "r", encoding="utf-8", errors="ignore") as file:
        for line in file:
            message = line.strip()

            if not message:
                continue

            if re.search(r"error|critical|failed|exception", message, re.I):
                incidents.append({
                    "severity": "HIGH",
                    "message": message
                })

            elif re.search(r"warning|deprecated", message, re.I):
                incidents.append({
                    "severity": "MEDIUM",
                    "message": message
                })

    return incidents[-20:]


@app.route("/")
def dashboard():
    cpu = psutil.cpu_percent(interval=0.5)
    memory = psutil.virtual_memory().percent
    disk_path = os.getenv("SystemDrive", "C:") + "\\" if os.name == "nt" else "/"
    disk = psutil.disk_usage(disk_path).percent

    incidents = analyze_logs()

    if cpu >= 90 or memory >= 90 or disk >= 90:
        status = "CRITICAL"
    elif cpu >= 75 or memory >= 75 or disk >= 75 or incidents:
        status = "WARNING"
    else:
        status = "HEALTHY"

    uptime_seconds = int(datetime.now().timestamp() - psutil.boot_time())

    hours, remainder = divmod(uptime_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    uptime = f"{hours}h {minutes}m {seconds}s"

    return render_template_string(
        DASHBOARD,
        cpu=cpu,
        memory=memory,
        disk=disk,
        incidents=incidents,
        incident_count=len(incidents),
        hostname=socket.gethostname(),
        status=status,
        uptime=uptime,
        updated=datetime.now().strftime("%d %b %Y, %I:%M:%S %p"),
        log_file=LOG_FILE
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)

