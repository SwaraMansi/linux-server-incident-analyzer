import base64
from datetime import datetime, timedelta, timezone
import os
import sqlite3
import tempfile
import threading
import unittest
import uuid

import requests
from werkzeug.serving import make_server

_test_database = tempfile.TemporaryDirectory()
os.environ["AGENT_TOKEN"] = "test-agent-token"
os.environ["DASHBOARD_USER"] = "test-user"
os.environ["DASHBOARD_PASSWORD"] = "test-password"
os.environ["MONITORING_DB_PATH"] = os.path.join(
    _test_database.name, "monitoring.db"
)

from app import app
from device_agent import collect_metrics, validate_server_url


class DistributedMonitoringTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.device_id = "test-" + str(uuid.uuid4())

    @staticmethod
    def dashboard_headers():
        credentials = base64.b64encode(b"test-user:test-password").decode("ascii")
        return {"Authorization": "Basic " + credentials}

    def send_metrics(self, device_id=None):
        payload = {
            "device_id": device_id or self.device_id,
            "hostname": "test-host",
            "os_name": "Windows",
            "os_version": "11",
            "cpu_percent": 20.5,
            "memory_percent": 42.0,
            "disk_percent": 61.25,
            "disk_path": "C:\\",
            "uptime_seconds": 3600,
            "top_processes": [
                {"name": "python.exe", "pid": 42, "memory_percent": 1.5}
            ],
        }
        return self.client.post(
            "/api/agent/metrics",
            json=payload,
            headers={"Authorization": "Bearer test-agent-token"},
        )

    def test_existing_dashboard_route_is_preserved(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Linux Server Health Monitor", response.data)

    def test_agent_ingestion_requires_bearer_token_and_valid_metrics(self):
        unauthorized = self.client.post(
            "/api/agent/metrics", json={"device_id": "unauthorized"}
        )
        self.assertEqual(unauthorized.status_code, 401)

        invalid = self.client.post(
            "/api/agent/metrics",
            json={"device_id": self.device_id},
            headers={"Authorization": "Bearer test-agent-token"},
        )
        self.assertEqual(invalid.status_code, 400)

        invalid_process = self.client.post(
            "/api/agent/metrics",
            json={
                "device_id": self.device_id,
                "hostname": "test-host",
                "os_name": "Windows",
                "cpu_percent": 20,
                "memory_percent": 30,
                "disk_percent": 40,
                "top_processes": [{"memory_percent": "not-a-number"}],
            },
            headers={"Authorization": "Bearer test-agent-token"},
        )
        self.assertEqual(invalid_process.status_code, 400)

        accepted = self.send_metrics()
        self.assertEqual(accepted.status_code, 202)

    def test_dashboard_and_device_apis_require_credentials(self):
        self.assertEqual(self.client.get("/devices").status_code, 401)
        self.assertEqual(self.client.get("/api/devices").status_code, 401)
        self.assertEqual(
            self.client.get(
                "/api/devices/missing/history"
            ).status_code,
            401,
        )

        self.send_metrics()
        dashboard = self.client.get(
            "/devices", headers=self.dashboard_headers()
        )
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Connected devices", dashboard.data)

        devices = self.client.get(
            "/api/devices", headers=self.dashboard_headers()
        )
        self.assertEqual(devices.status_code, 200)
        device = next(
            item for item in devices.get_json()
            if item["device_id"] == self.device_id
        )
        self.assertTrue(device["online"])
        self.assertEqual(device["cpu_percent"], 20.5)
        self.assertEqual(device["top_processes"][0]["name"], "python.exe")

        history = self.client.get(
            "/api/devices/{}/history".format(self.device_id),
            headers=self.dashboard_headers(),
        )
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.get_json()), 1)
        self.assertEqual(history.get_json()[0]["disk_percent"], 61.25)

    def test_device_is_offline_after_heartbeat_window(self):
        self.send_metrics()
        last_seen = (datetime.now(timezone.utc) - timedelta(seconds=30)).isoformat()
        with sqlite3.connect(os.environ["MONITORING_DB_PATH"]) as connection:
            connection.execute(
                "UPDATE devices SET last_seen = ? WHERE device_id = ?",
                (last_seen, self.device_id),
            )

        devices = self.client.get(
            "/api/devices", headers=self.dashboard_headers()
        ).get_json()
        device = next(
            item for item in devices
            if item["device_id"] == self.device_id
        )
        self.assertFalse(device["online"])

    def test_device_agent_communicates_over_local_http(self):
        server = make_server("127.0.0.1", 0, app)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            payload = collect_metrics(self.device_id)
            response = requests.post(
                "http://127.0.0.1:{}/api/agent/metrics".format(
                    server.server_port
                ),
                json=payload,
                headers={"Authorization": "Bearer test-agent-token"},
                timeout=5,
            )
            self.assertEqual(response.status_code, 202)
            self.assertEqual(response.json()["device_id"], self.device_id)
            devices = self.client.get(
                "/api/devices", headers=self.dashboard_headers()
            ).get_json()
            self.assertTrue(
                any(item["device_id"] == self.device_id for item in devices)
            )
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

    def test_agent_url_policy_limits_insecure_http_to_opted_in_private_lan(self):
        validate_server_url("https://monitor.example.test")
        validate_server_url("http://127.0.0.1:8000")
        with self.assertRaises(ValueError):
            validate_server_url("http://172.29.38.207:8000")

        validate_server_url(
            "http://172.29.38.207:8000", allow_insecure_lan_http=True
        )
        with self.assertRaises(ValueError):
            validate_server_url(
                "http://203.0.113.10:8000", allow_insecure_lan_http=True
            )


if __name__ == "__main__":
    unittest.main()
