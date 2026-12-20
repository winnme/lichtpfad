"""Profile gating and positive device confirmation."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import lamp_profiles as lamps


class LampProfiles(unittest.TestCase):
    def setUp(self):
        self.node = {
            "address": 2,
            "uuid": "ab" * 16,
            "selected": True,
            "available": True,
            "verified": True,
            "controls_allowed": True,
            "pending_controls": 0,
            "functions": 127,
            "elements": 3,
            "capabilities": 15,
            "company": 0x0563,
            "product": 6999,
            "composition_vid": 2624,
            "firmware": "1.9.0",
            "hardware": "1",
            "uptime_ms": 400000,
            "stale_after_ms": 180000,
            "threshold_seen_ms": 399800,
            "run_time_seen_ms": 399850,
            "threshold": 2000,
            "run_time": 120000,
        }
        self.desired = lamps.profile(self.node)
        self.desired["settings"]["threshold"] = 500
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "before.json"

    def test_inventory(self):
        row = lamps.inspect_node(self.node)
        self.assertNotIn("uuid", row)
        self.assertEqual(row["settings"]["threshold"], 2000)
        self.assertEqual(
            lamps.changes(self.desired, self.node), {"threshold": [2000, 500]}
        )
        for change in [
            {"verified": False},
            {"pending_controls": 1},
            {"available": False},
            {"selected": False},
            {"company": 2},
            {"firmware": "1.9.1"},
            {"product": 123},
            {"functions": 16},
            {"threshold_seen_ms": 0},
            {"run_time_seen_ms": 1},
            {"run_time": 0xFFFFFF},
        ]:
            with self.assertRaises(ValueError):
                lamps.changes(self.desired, self.node | change)
        for settings in [{"brightness": 0}, {"threshold": -1}, {"run_time": True}]:
            with self.assertRaises(ValueError):
                lamps.changes(self.desired | {"settings": settings}, self.node)

    @patch.object(lamps.time, "sleep")
    def test_confirm(self, _sleep):
        writes = []

        def send(field, value):
            writes.append((field, value))
            self.assertEqual(json.loads(self.path.read_text())["settings"][field], 2000)
            self.node[field] = value
            self.node[field + "_seen_ms"] += 1

        lamps.apply_profile(self.desired, self.node.copy, send, self.path)
        self.assertEqual(writes, [("threshold", 500)])
        lamps.apply_profile(self.desired, self.node.copy, send, self.path)
        self.assertEqual(len(writes), 1)

    @patch.object(lamps.time, "monotonic", side_effect=[0, 61])
    def test_no_confirmation(self, _clock):
        self.desired["settings"]["run_time"] = 10000
        writes = []
        with self.assertRaises(TimeoutError):
            lamps.apply_profile(
                self.desired, self.node.copy, lambda k, v: writes.append(k), self.path
            )
        self.assertEqual(writes, ["threshold"])


if __name__ == "__main__":
    unittest.main()
