
# Linux Server Health Monitoring & Incident Analyzer

A Python-based Linux server monitoring and incident analysis project that collects system health metrics, analyzes application logs, identifies potential incidents, and presents monitoring information through a web dashboard.

## Live Dashboard

**Dashboard:** http://32.236.187.67:8000

The dashboard is publicly accessible and refreshes automatically every 15 seconds.

## Features

- CPU utilization monitoring
- Memory utilization monitoring
- Root disk usage monitoring
- Linux server hostname and uptime
- Application log analysis
- Automatic incident classification
- HIGH and MEDIUM severity detection
- JSON health report generation
- Bash-based Linux diagnostics
- Web-based monitoring dashboard

## Technology Stack

- Python
- Flask
- psutil
- Bash and Linux
- Gunicorn
- AWS EC2 (Ubuntu)
- systemd
- Git and GitHub

## Project Structure

```text
linux-server-incident-analyzer/
│
├── app.py
├── monitor.py
├── health_check.sh
├── sample_app.log
├── requirements.txt
├── README.md
└── .gitignore
```

## Run Locally

Clone the repository:

```bash
git clone https://github.com/SwaraMansi/linux-server-incident-analyzer.git
cd linux-server-incident-analyzer
```

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the monitoring script:

```bash
python3 monitor.py --log sample_app.log
```

Start the dashboard:

```bash
python3 app.py
```

Open http://127.0.0.1:8000 in your browser.

## AWS Deployment

The application is deployed on an AWS EC2 Ubuntu instance.

- Gunicorn runs the Flask application.
- systemd manages the application service.
- The dashboard is accessible through the EC2 public IP.

## Incident Detection

The application analyzes log messages and classifies detected incidents:

- HIGH: Errors, critical events, failures and exceptions.
- MEDIUM: Warnings and deprecated messages.

The dashboard currently analyzes the included sample application log.

## Future Improvements

- Email and alert notifications
- Historical metric visualization
- Configurable alert thresholds
- Secure HTTPS deployment
- Real-time log streaming

## Author

Swara Mansi Sinha

GitHub: https://github.com/SwaraMansi
```
