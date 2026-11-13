
# Linux Server Health Monitoring & Incident Analyzer

A Python and Bash-based tool to monitor Linux system resources, analyze application logs, detect incidents, and generate structured JSON reports.

## Features

- Monitor CPU, memory, and disk utilization.
- Identify top processes by memory usage.
- Analyze application logs using regular expressions.
- Classify incidents into CRITICAL, HIGH, and MEDIUM severity levels.
- Generate timestamped JSON health reports.
- Run Linux diagnostics using Bash commands.

## Tech Stack

- Python
- Bash / Shell Scripting
- Linux (Ubuntu)
- psutil
- Regular Expressions
- JSON

## Project Structure

```text
linux_server_incident_analyzer/
├── monitor.py
├── health_check.sh
├── sample_app.log
├── requirements.txt
├── README.md
└── reports/
```

## Setup and Execution

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
chmod +x health_check.sh
```

Run system diagnostics:

```bash
./health_check.sh
```

Run the monitoring tool:

```bash
python3 monitor.py --log sample_app.log
```

## Custom Threshold Testing

```bash
python3 monitor.py --cpu-threshold 0 --memory-threshold 0 --disk-threshold 0 --log sample_app.log
```

This command simulates threshold breaches for testing incident detection.

## Output

The tool generates timestamped JSON reports containing:

- System resource metrics
- Threshold validation results
- Top memory-consuming processes
- Log findings and severity
- Suggested next steps

## Learning Outcomes

- Linux system diagnostics
- Python-based system monitoring
- Log analysis and troubleshooting
- Incident classification
- Shell scripting and automation
