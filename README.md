# Linux Server Health Monitoring & Incident Analyzer

A Python/Flask application for host health monitoring and log-based incident analysis. Distributed monitoring adds authenticated Windows and Linux agents, SQLite metric history, and a password-protected device dashboard without replacing the existing `/` dashboard or `monitor.py`.

## Features

- Existing CPU, memory, disk, uptime and application log incident dashboard at `/`
- Existing JSON health reports from `monitor.py`
- Windows and Linux monitoring agents reporting CPU, memory, disk, uptime and top processes every 5 seconds
- Bearer-token authenticated agent ingestion at `POST /api/agent/metrics`
- SQLite device snapshots and metric history
- Basic-auth protected device dashboard at `/devices` and dashboard APIs
- Online/offline state based on a 20-second heartbeat window

## Install and configure the server

Python 3.9 or newer is recommended. From the repository root, create a virtual environment and install dependencies.

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.server.example .env
```

Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.server.example .env
```

Edit `.env` and replace `AGENT_TOKEN` and `DASHBOARD_PASSWORD` with different, randomly generated values. Generate a value with:

```text
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Keep `.env` private. `MONITORING_DB_PATH` may be set to a persistent SQLite path; otherwise the database is created under `instance/distributed_monitoring.db`.

Start the server:

Windows PowerShell:

```powershell
python .\app.py
```

Linux:

```bash
python3 app.py
```

The existing dashboard remains at `http://127.0.0.1:8000/`. Open `http://127.0.0.1:8000/devices` and enter the `DASHBOARD_USER` and `DASHBOARD_PASSWORD` from `.env` when prompted.

## Run a local agent

For a same-machine local test, use the same `AGENT_TOKEN` configured on the server. In a separate terminal with the project environment active, set the agent settings and run the agent.

Windows PowerShell:

```powershell
$env:MONITORING_SERVER_URL = "http://127.0.0.1:8000"
$env:AGENT_TOKEN = "the-AGENT_TOKEN-value-from-.env"
$env:AGENT_INTERVAL_SECONDS = "5"
python .\device_agent.py
```

Linux:

```bash
export MONITORING_SERVER_URL="http://127.0.0.1:8000"
export AGENT_TOKEN="the-AGENT_TOKEN-value-from-.env"
export AGENT_INTERVAL_SECONDS=5
python3 device_agent.py
```

The agent reports immediately and then every five seconds. Press `Ctrl+C` to stop it. For a separate monitored computer, copy `device_agent.py` and `.env.agent.example` to that computer, install Python, create `.env` from the example, and set the central server's HTTPS URL and matching token.

Windows PowerShell agent setup:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install psutil requests python-dotenv
# Copy device_agent.py and .env.agent.example into this folder first.
Copy-Item .env.agent.example .env
# Edit .env, then:
python .\device_agent.py
```

Linux agent setup:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install psutil requests python-dotenv
# Copy device_agent.py and .env.agent.example into this folder first.
cp .env.agent.example .env
# Edit .env, then:
python3 device_agent.py
```

Use HTTPS for agents connecting over a network. Plain HTTP is permitted only for `localhost`/`127.0.0.1` local testing or, with the explicit opt-in below, trusted RFC1918 private-LAN testing. Never send the bearer token over public HTTP. Put remote deployments behind an HTTPS reverse proxy; do not expose the Flask development server directly to the public internet.

## Trusted private-LAN testing (HTTP opt-in)

Use this section only on a trusted private network. The agent token is sent in clear text over HTTP, so any device able to observe that LAN traffic could capture it. HTTPS remains the recommended choice. This opt-in accepts only literal RFC1918 IPv4 addresses; public HTTP targets remain rejected.

### Find the server's LAN address

On the Windows server, run:

```powershell
$route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object RouteMetric | Select-Object -First 1
Get-NetIPAddress -InterfaceIndex $route.InterfaceIndex -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -ne '127.0.0.1' -and $_.IPAddress -notlike '169.254.*' } |
    Select-Object InterfaceAlias,IPAddress,PrefixLength
Get-NetConnectionProfile -InterfaceIndex $route.InterfaceIndex
```

Use the IPv4 address and prefix shown (for example, `192.168.1.50/24`). Confirm the Wi-Fi/Ethernet connection is on a network you trust before changing its profile to **Private**. Do not change a public/shared Wi-Fi network to Private just to make monitoring work.

The Flask app already binds to `0.0.0.0:8000`, so it listens on network interfaces as well as localhost. Start it on the server:

```powershell
python .\app.py
```

In another PowerShell window, check that it is listening:

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen
```

### Add a narrowly scoped Windows Firewall rule

Windows Firewall is enabled on all profiles by default. Only on a trusted network whose profile is **Private**, open an elevated PowerShell and replace the sample IP/subnet with the server IP and LAN subnet found above:

```powershell
$serverIp = '192.168.1.50'
$lanSubnet = '192.168.1.0/24'
New-NetFirewallRule `
    -DisplayName 'Incident Analyzer LAN agents (Private)' `
    -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8000 `
    -LocalAddress $serverIp -RemoteAddress $lanSubnet -Profile Private
```

This rule is limited to TCP 8000, the server's LAN address, the local subnet, and the Private profile. Do not create an `Any` profile or `Any` remote-address rule. If the network is currently Public, keep it Public and do not add this rule; connect to a trusted private network first. Remove the test rule when finished:

```powershell
Remove-NetFirewallRule -DisplayName 'Incident Analyzer LAN agents (Private)'
```

### Configure the second laptop

Copy only `device_agent.py` and `.env.agent.example` to the second device. Do **not** copy the server's `.env`, which also contains dashboard credentials. On the second Windows laptop, install dependencies and create its own agent `.env`:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install psutil requests python-dotenv
if (-not (Test-Path .env)) { Copy-Item .env.agent.example .env }
```

Edit that laptop's `.env` with:

```env
MONITORING_SERVER_URL=http://192.168.1.50:8000
AGENT_TOKEN=<copy the server AGENT_TOKEN using a trusted private method>
AGENT_INTERVAL_SECONDS=5
AGENT_NAME=LAN-Laptop-2
ALLOW_INSECURE_LAN_HTTP=1
```

Replace the sample IP with the server's current LAN IP. Copy only the agent token, not `DASHBOARD_PASSWORD`, and never paste either secret into chat. The LAN HTTP setting is an explicit opt-in and works only for RFC1918 IPv4 addresses.

Before starting the agent, check network reachability from the second Windows laptop:

```powershell
Test-NetConnection 192.168.1.50 -Port 8000
```

`TcpTestSucceeded` must be `True`. Then run:

```powershell
python .\device_agent.py
```

For a Linux laptop, create a virtual environment and `.env` similarly, install `psutil requests python-dotenv`, and run `python3 device_agent.py`. Test the port first with `nc -vz 192.168.1.50 8000`. Set the same agent `.env` values above; protect that file with `chmod 600 .env`.

### Verify devices, authentication, and offline status

Open `http://<SERVER_LAN_IP>:8000/devices` from a LAN browser and sign in with the server's dashboard credentials. Each independently installed agent has its own persistent device UUID and should appear as a separate row. CPU, memory, disk, uptime, process information, and online state refresh every five seconds.

An unauthenticated agent request must fail with HTTP 401. For example, from PowerShell:

```powershell
curl.exe -i -X POST http://192.168.1.50:8000/api/agent/metrics `
    -H 'Authorization: Bearer invalid-test-token' `
    -H 'Content-Type: application/json' -d '{}'
```

Stop one agent with `Ctrl+C`; it should show offline after 20 seconds while the other continues reporting. Do not stop or disable Windows Firewall to troubleshoot. Check the server IP/profile, the narrow rule above, and `Test-NetConnection` instead.

## Routes and authentication

| Route | Purpose | Authentication |
|---|---|---|
| `/` | Existing host and incident dashboard | None (as before) |
| `/devices` | Device monitoring dashboard | Dashboard Basic Auth |
| `POST /api/agent/metrics` | Receive agent metrics | `Authorization: Bearer <AGENT_TOKEN>` |
| `GET /api/devices` | List devices and latest metrics/status | Dashboard Basic Auth |
| `GET /api/devices/<device_id>/history?limit=120` | Read stored CPU/memory/disk history | Dashboard Basic Auth |

Agent IDs persist in a UUID file in the user's home directory so restarts retain device identity. The agent reports process names, PIDs and memory use only; it does not send command lines or usernames.

## Existing log analyzer

Run the existing command-line analyzer independently:

```bash
python monitor.py --log sample_app.log
```

It writes JSON reports under `reports/` by default.

## Tests

Run the route and local HTTP agent communication tests:

```bash
python -m unittest discover -s tests -v
```

## Production notes

- Use strong, separate agent and dashboard secrets.
- Store `.env` securely and restrict access to the SQLite database directory.
- Use HTTPS for remote traffic and restrict access through a firewall/reverse proxy.
- The default SQLite setup is intended for small deployments; larger installations may need a database designed for concurrent writes and time-series retention.
