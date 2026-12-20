"""Use ephemeral keys and a simulated gateway to test the guarded release workflow."""

import hashlib
import json
import os
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import serialization as pem

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import release_guard as guard


class ReleaseGuard(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.board = guard.BOARDS["wroom-32"]
        self.phrase = os.urandom(18).hex()
        self.records = [[80, "ab" * 27, zlib.crc32(b"ab" * 27)]]

    def test_portable_archive_checks_binding_and_length(self):
        session = MagicMock()
        status = {
            "phase": 0,
            "archive": True,
            "device": "02" * 6,
            "network": "ab" * 16,
            "revision": 3,
            "bytes": 100,
        }
        blob = (
            b"LPCF\x01\x00\x02\x00"
            + bytes.fromhex(status["network"])
            + (3).to_bytes(8, "little")
            + os.urandom(68)
        )
        response = session.get.return_value.__enter__.return_value
        response.status_code = 200
        response.iter_content.return_value = [blob[:7], blob[7:]]

        def read(**changes):
            return guard.portable_archive(
                lambda _: status | changes, session, "http://gateway.invalid"
            )

        self.assertEqual(read(bytes=0, revision=0)[1], b"")
        session.get.assert_not_called()
        self.assertEqual(read()[1], blob)
        self.assertNotEqual(read(), read(pairing=1))
        self.assertNotEqual(read(), read(device="01" * 6))
        for changed in [
            {"phase": 3},
            {"network": "bc" * 16},
            {"revision": 2},
            {"bytes": 101},
            {"bytes": 99},
            {"bytes": 0},
            {"bytes": 4194305},
        ]:
            with self.assertRaises(ValueError):
                read(**changed)
        response.status_code = 302
        with self.assertRaises(ValueError):
            read()

    def test_signed_asset(self):
        key = guard.Ed25519PrivateKey.generate()
        secret = self.folder / "key"
        public = self.folder / "pub"
        secret.write_bytes(
            key.private_bytes(
                pem.Encoding.PEM,
                pem.PrivateFormat.PKCS8,
                pem.BestAvailableEncryption(self.phrase.encode()),
            )
        )
        public.write_bytes(
            key.public_key().public_bytes(
                pem.Encoding.PEM, pem.PublicFormat.SubjectPublicKeyInfo
            )
        )
        name = self.board.prefix + "2.12.0-ota.bin"
        data = bytearray(36)
        data[0] = 0xE9
        data[32:36] = bytes.fromhex("3254cdab")
        data.extend(self.board.prefix.encode() + b"winnme.lichtpfad\x002.12.0\x00")
        data.extend(hashlib.sha256(data).digest())
        (self.folder / name).write_bytes(data)
        manifest = self.folder / "SHA256SUMS"
        manifest.write_text(hashlib.sha256(data).hexdigest() + "  " + name + "\n")
        guard.sign(self.folder, secret, self.phrase.encode())

        def verify():
            return guard.verified_image(self.folder, public, self.board, "2.12.0")

        self.assertEqual(verify(), data)
        with self.assertRaises(ValueError):
            guard.verified_image(self.folder, public, guard.BOARDS["c3"], "2.12.0")
        (self.folder / name).write_bytes(data[:-1])
        with self.assertRaises(ValueError):
            verify()
        manifest.write_text("")
        with self.assertRaises(InvalidSignature):
            verify()

    def test_rejected_upload(self):
        session = MagicMock()
        session.post.return_value = MagicMock(status_code=200, text="Update Failed!")
        with self.assertRaisesRegex(ValueError, "Gateway rejected"):
            guard.upload(session, "http://gateway.invalid", b"sample")

    def test_policy(self):
        guard.eligible("2.12.0-rc.3", "2.12.0", "stable", False)
        guard.eligible("2.12.0", "2.11.0", "stable", True)
        guard.eligible("2.12.0", "2.13.0-beta.2", "beta", False)
        for version in ("2.11.0", "2.12.0", "2.13.0-rc.1", "2.14.0-beta.1", "../other"):
            with self.assertRaises(ValueError):
                guard.eligible("2.12.0", version, "stable", False)

    def test_backup(self):
        def read(route):
            return {
                "version": 1,
                "records": self.records if route.endswith("=80") else [],
            }

        data = guard.archive(read)
        self.assertEqual(json.loads(data)["records"], self.records)
        blob = guard.encrypt(self.phrase, data)
        self.assertNotIn(data, blob)
        self.assertEqual(guard.decrypt(self.phrase, blob), data)
        with self.assertRaises(InvalidTag):
            guard.decrypt(self.phrase, blob[:-1] + bytes([blob[-1] ^ 1]))
        self.records[0][2] ^= 1
        with self.assertRaises(ValueError):
            guard.archive(read)
        self.records = []
        with self.assertRaises(ValueError):
            guard.archive(read)

    @patch.object(guard.time, "sleep")
    @patch.object(guard.requests, "Session")
    def test_ota(self, session, _sleep):
        http = session.return_value.__enter__.return_value
        status = {
            "configured": True,
            "gateway_version": "2.11.0",
            "mesh_ready": True,
            "busy": False,
            "firmware_pending_validation": False,
            "auto_update_running": False,
            "restarting": False,
            "release_asset_prefix": self.board.prefix,
            "mesh_rx_messages": 1,
        }

        def fetch(url, **options):
            self.assertFalse(options["allow_redirects"])
            response = MagicMock(status_code=200)
            if url.endswith("/status"):
                payload = status
            elif url.endswith("/nodes"):
                payload = {
                    "nodes": [
                        {
                            "selected": True,
                            "available": True,
                            "address": 2,
                            "pending_controls": 0,
                        }
                    ]
                }
            elif "backup?" in url:
                payload = {
                    "version": 1,
                    "records": self.records if url.endswith("=80") else [],
                }
            else:
                payload = {"busy": False}
            response.json.return_value = payload
            return response

        def upload(url, **options):
            self.assertTrue(args.backup.exists())
            self.assertEqual(options["files"]["update"][1], b"sample")
            status["gateway_version"] = args.target
            return MagicMock(status_code=200, text="Update Successful!")

        http.get.side_effect = fetch
        http.post.side_effect = upload
        args = SimpleNamespace(
            gateway="http://gateway.invalid",
            board=self.board.name,
            target="2.12.0",
            install=True,
            rollback=False,
            channel="stable",
            hour=None,
            backup=self.folder / "backup",
        )
        status["busy"] = True
        with self.assertRaises(ValueError):
            guard.gateway(args, b"sample", "", self.phrase)
        http.post.assert_not_called()
        status["busy"] = False
        guard.gateway(args, b"sample", "", self.phrase)
        http.post.assert_called_once()
        self.assertEqual(args.backup.stat().st_mode & 0o777, 0o600)

        args.target = "3.0.1"
        original = (("binding",), b"original")
        changed = (("binding",), b"changed")
        for stage, reads in [
            ("before", [original, changed]),
            ("after", [original, original, changed]),
        ]:
            with self.subTest(stage=stage):
                status["gateway_version"] = "3.0.0"
                args.backup = self.folder / (stage + ".lpedit")
                http.post.reset_mock()
                with (
                    patch.object(guard, "portable_archive", side_effect=reads),
                    self.assertRaisesRegex(ValueError, f"changed {stage} OTA"),
                ):
                    guard.gateway(args, b"sample", "", self.phrase)
                copy = args.backup.with_suffix(".lpedit.lpcfg")
                self.assertEqual(copy.read_bytes(), original[1])
                self.assertEqual(copy.stat().st_mode & 0o777, 0o600)
                history = args.backup.with_suffix(".lpedit.jsonl")
                if stage == "before":
                    http.post.assert_not_called()
                    self.assertFalse(history.exists())
                else:
                    http.post.assert_called_once()
                    self.assertIn("unconfirmed", history.read_text())

        def lost_reply(url, **options):
            upload(url, **options)
            raise guard.requests.exceptions.ReadTimeout()

        http.post.side_effect = lost_reply
        for changed_archive in (False, True):
            with self.subTest(lost_reply=True, changed_archive=changed_archive):
                http.post.reset_mock()
                status["gateway_version"] = "3.0.0"
                args.backup = self.folder / f"timeout-{changed_archive}.lpedit"
                reads = [original, original, changed if changed_archive else original]
                with patch.object(guard, "portable_archive", side_effect=reads):
                    if changed_archive:
                        with self.assertRaisesRegex(ValueError, "changed after OTA"):
                            guard.gateway(args, b"sample", "", self.phrase)
                    else:
                        guard.gateway(args, b"sample", "", self.phrase)
                http.post.assert_called_once()
                history = args.backup.with_suffix(".lpedit.jsonl")
                outcome = json.loads(history.read_text().splitlines()[-1])
                self.assertEqual(
                    outcome["result"], "unconfirmed" if changed_archive else "confirmed"
                )


if __name__ == "__main__":
    unittest.main()
