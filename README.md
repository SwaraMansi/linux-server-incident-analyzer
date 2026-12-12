# Linux Server Incident Analyzer

Linux Server Incident Analyzer combines a health dashboard with lightweight monitoring for a small fleet of Windows and Linux machines. It is useful for checking system resources, spotting possible incidents, and keeping a short history of device activity from one central location.

## Features

- **Local server dashboard:** View CPU, memory, and disk usage, system uptime, hostname, and recent application-log incidents for the machine running Flask.
- **Distributed device monitoring:** Install a small agent on Windows or Linux devices to send resource and process information to a central server.
- **Live device status:** Refresh metrics every five seconds and mark devices offline when no heartbeat is received within 20 seconds.
- **Metric history:** Store collected CPU, memory, and disk readings in SQLite for the most recent 24 hours.
- **Log-based incident detection:** Identify critical, high, and medium-severity messages in application logs and include the latest findings in the dashboard.
- **Command-line reports:** Generate timestamped JSON health reports with custom CPU, memory, and disk thresholds.
- **Protected dashboards and APIs:** Require Basic Auth for the distributed dashboard and bearer-token authentication for agent metric uploads.
- **Persistent device identities:** Keep a stable UUID for each agent installation so a reboot or restart does not create a duplicate device.
- **Privacy-conscious process reporting:** Share process names, PIDs, and memory use only, without command lines or usernames.
- **Secure transport safeguards:** Prefer HTTPS and restrict plain HTTP agent connections to explicitly opted-in RFC1918 private networks.

## Requirements

- Python 3.9 or newer
- Windows or Linux
- A browser for the dashboards

## Start the server

Create a virtual environment and install the dependencies:

```bash
python -m venv .venv
```

Activate it:

**Windows**

```powershell
.venv\Scripts\Activate.ps1
```

**Linux**

```bash
source .venv/bin/activate
```

Then install the packages:

```bash
python -m pip install -r requirements.txt
```

Create the server configuration:

**Windows**

```powershell
Copy-Item .env.server.example .env
```

**Linux**

```bash
cp .env.server.example .env
```

Open `.env` and replace the example values. Generate separate secrets with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The server settings are:

```env
AGENT_TOKEN=<one random secret for all agents>
DASHBOARD_USER=<dashboard login name>
DASHBOARD_PASSWORD=<a different random secret>
MONITORING_DB_PATH=instance/distributed_monitoring.db
```

Start the app:

```bash
python app.py
```

Open the local health dashboard at `http://127.0.0.1:8000/`. The distributed dashboard is at `http://127.0.0.1:8000/devices` and requires the dashboard credentials.

## Add a monitored device

Copy `device_agent.py` and `.env.agent.example` to the computer you want to monitor. On that computer, create a virtual environment and install the agent dependencies:

```bash
python -m pip install psutil requests python-dotenv
```

Create `.env` next to `device_agent.py` and set:

```env
MONITORING_SERVER_URL=https://your-monitoring-server.example
AGENT_TOKEN=<the server AGENT_TOKEN>
AGENT_INTERVAL_SECONDS=5
AGENT_NAME=Office-Laptop
```

Start the agent:

**Windows**

```powershell
python device_agent.py
```

**Linux**

```bash
python3 device_agent.py
```

The agent sends its first report immediately and then every five seconds. Keep its `.env` private. It gives each installation a persistent device ID under `~/.linux_server_monitor_device_id`, so restarting the agent does not create a duplicate device.

## Local and private-network testing

For a same-machine test, set `MONITORING_SERVER_URL=http://127.0.0.1:8000`. The agent also allows plain HTTP for an RFC1918 private address, but only when this opt-in is set explicitly:

```env
MONITORING_SERVER_URL=http://192.168.1.50:8000
ALLOW_INSECURE_LAN_HTTP=1
```

Plain HTTP exposes the bearer token to anyone who can inspect the network traffic. Use HTTPS for any real or remote deployment. Public HTTP URLs are always rejected.

If you use the Flask server on a private network, make sure port 8000 is reachable through the machine's firewall and that only trusted devices can access it. Do not expose the Flask development server directly to the internet.

## Incident reports

For a one-off log and health check, run:

```bash
python monitor.py --log sample_app.log
```

Repeat `--log` to inspect multiple files. The command writes a timestamped JSON report to `reports/` and applies the default thresholds of 85% CPU, 85% memory, and 90% disk usage:

```bash
python monitor.py --log sample_app.log --cpu-threshold 80 --memory-threshold 80 --disk-threshold 90
```

The lighter shell diagnostic is available on Linux:

```bash
bash health_check.sh
```

## Routes

| Route | Purpose | Authentication |
|---|---|---|
| `/` | Local host metrics and application-log incidents | None |
| `/devices` | Distributed device dashboard | Dashboard Basic Auth |
| `POST /api/agent/metrics` | Agent metric ingestion | Bearer agent token |
| `GET /api/devices` | Device list and latest status | Dashboard Basic Auth |
| `GET /api/devices/<device_id>/history?limit=120` | CPU, memory, and disk history | Dashboard Basic Auth |

## Tests

```bash
python -m unittest discover -s tests -v
```
