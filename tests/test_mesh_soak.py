"""Gateway telemetry, wrapping counters, restart and privacy regressions."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mesh_soak


class SoakTest(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "/steinel/status": {
                "gateway_version": "2.12.0",
                "mesh_ready": True,
                "firmware_pending_validation": False,
                "mesh_tx_attempts": 30,
                "mesh_rx_messages": 3,
                "connected_ssid": "PRIVATE",
            },
            "/api/health": dict.fromkeys(
                [
                    "uptimeMs",
                    "heap",
                    "heapFreeMin",
                    "largest",
                    "fragmentationPct",
                    "loopStackFreeMin",
                    "httpStackFreeMin",
                    "allocationFailures",
                    "queue",
                    "capacity",
                    "timeouts",
                    "resetReason",
                ],
                1,
            ),
            "/api/nodes": {
                "nodes": [
                    {"selected": False},
                    {
                        "selected": True,
                        "address": 6,
                        "available": True,
                        "pending_controls": 0,
                        "uptime_ms": 4,
                        "threshold_seen_ms": 0xFFFFFFFE,
                        "run_time_seen_ms": 0,
                        "uuid": "PRIVATE",
                        "read_health": {"rssi": [-92], "extra": "PRIVATE"},
                    },
                ]
            },
        }

    def test_metrics(self):
        row = mesh_soak.sample(self.payload.__getitem__)
        self.assertNotIn("PRIVATE", json.dumps(row))
        self.assertEqual(len(row["nodes"]), 1)
        self.assertEqual(row["nodes"][0]["threshold_age_ms"], 6)
        self.assertIsNone(row["nodes"][0]["run_time_age_ms"])
        rows = [
            dict(row, time=i, uptimeMs=v)
            for i, v in enumerate([0xFFFFFFFE, 5, 10000, 1])
        ]
        result = mesh_soak.summarize(rows + [{"error": "Timeout"}])
        self.assertEqual(result["restarts"], 1)
        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["duration_s"], 3)
        self.assertEqual(mesh_soak.summarize([])["samples"], 0)

    def test_traffic(self):
        def snapshot(t, uptime, tx, counts):
            row = mesh_soak.sample(self.payload.__getitem__)
            row["nodes"][0]["counts"] = [[0, 0], counts] + [[0, 0]] * 6
            return dict(row, time=t, uptimeMs=uptime, tx=tx)

        first = snapshot(0, 0x100000000 - 30000, 50, [12, 6])
        self.assertIsNone(mesh_soak.summarize([first])["tx_per_minute"])
        result = mesh_soak.summarize(
            [
                first,
                {"error": "Timeout"},
                snapshot(120, 90000, 90, [17, 8]),
                snapshot(180, 150000, 110, [9, 5]),
                snapshot(240, 1, 0, [0, 0]),
            ]
        )
        self.assertEqual(result["tx_per_minute"], 20)
        self.assertEqual(result["max_gap_s"], 120)
        self.assertEqual(result["excluded_intervals"], 1)
        # The failed sample breaks the first interval despite identical RX.
        self.assertEqual(result["longest_tx_without_rx_ms"], 60000)
        self.assertEqual(
            result["devices"][6],
            {"excluded": 1, "reads": {"onoff": {"ok": 5, "failed": 2}}},
        )

    def test_longest_tx_without_rx_wrap_and_recovery_counts_only_active_intervals(self):
        def row(ms, tx, rx=10, version="a"):
            return {"uptimeMs": ms, "tx": tx, "rx": rx, "version": version}

        rows = [row(0xFFFFFF00, 1), row(0, 2), row(1000, 3), row(2000, 4, 11)]
        self.assertEqual(mesh_soak.longest_tx_without_rx(rows), 1256)
        for interruption in (
            {"error": "Timeout"},
            row(2000, 2),
            row(2000, 3, 11),
            row(2000, 3, 10, "b"),
            row(10, 0, 0),
        ):
            with self.subTest(interruption=interruption):
                samples = [row(0, 1), row(1000, 2), interruption, row(3000, 4)]
                self.assertEqual(mesh_soak.longest_tx_without_rx(samples), 1000)
        reboot = [row(0, 1), row(1000, 2), row(10, 0, 0), row(3000, 4, 0)]
        self.assertEqual(mesh_soak.longest_tx_without_rx(reboot), 2990)

    def test_gateway(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(mesh_soak.requests, "Session") as session,
        ):
            path = Path(temp) / "report"
            http = session.return_value.__enter__.return_value
            http.get.return_value.status_code = 401
            with self.assertRaises(PermissionError):
                mesh_soak.monitor("http://gateway.invalid", "", path)
            http.get.assert_called_once_with(
                "http://gateway.invalid/steinel/status",
                timeout=8,
                allow_redirects=False,
            )
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                mesh_soak.monitor("http://gateway.invalid", "", path)
            for url in (
                "file:///tmp/x",
                "http://user@example.com",
                "https://gateway.invalid/path",
            ):
                with self.assertRaises(ValueError):
                    mesh_soak.monitor(url, "", path)


if __name__ == "__main__":
    unittest.main()
