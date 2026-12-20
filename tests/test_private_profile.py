"""Generate disposable profiles without touching an installed gateway."""

import base64
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from private_profile import BOARDS, ROOT, generate


class Profiles(unittest.TestCase):
    def test_default_boards_offer_timed_dynamic_encryption(self):
        for board in BOARDS.values():
            config = ROOT / "esphome" / f"lichtpfad-{board.name}.yaml"
            result = subprocess.run(
                [os.environ.get("ESPHOME", "esphome"), "config", config],
                capture_output=True, check=True, text=True,
            ).stdout
            self.assertIn("  encryption: {}", result)
            self.assertIn("  timeout: 10min", result)
            self.assertIn("action: lichtpfad_authorize", result)

    def test_isolation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "esphome").symlink_to(ROOT / "esphome", target_is_directory=True)
            generated = set()
            for board in BOARDS.values():
                profile = generate(board, board.name, root)
                path = profile.parent / "secrets.yaml"
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(profile.parent.stat().st_mode & 0o777, 0o700)
                entries = yaml.safe_load(path.read_text())
                self.assertEqual(
                    len(base64.b64decode(entries["gateway_api"], validate=True)), 32
                )
                self.assertEqual(len(entries["gateway_initial"]), 32)
                for secret in entries.values():
                    self.assertNotIn(secret, generated)
                    self.assertNotIn(secret, profile.read_text())
                    generated.add(secret)
                with self.assertRaises(FileExistsError):
                    generate(board, board.name, root)
                result = subprocess.run(
                    [os.environ.get("ESPHOME", "esphome"), "config", profile],
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, board.name)
                self.assertIn(b"encryption:\n    key: !secret ", result.stdout)
                self.assertIn(f"build/private-{board.name}".encode(), result.stdout)
            with self.assertRaises(ValueError):
                generate(board, "../not-a-label", root)


if __name__ == "__main__":
    unittest.main()
