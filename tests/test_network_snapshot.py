import importlib.util
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import MagicMock, patch

spec = importlib.util.spec_from_file_location(
    "snapshot", Path(__file__).resolve().parents[1] / "scripts/network_snapshot.py"
)
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class Snapshot(unittest.TestCase):
    def test_roundtrip(self):
        password = "synthetic fixture only"
        data = bytes(range(256)) * (s.SIZE // 256)
        fw = b"f" * 32
        blob = s.seal(password, b"abcdef", fw, data)
        self.assertNotIn(data[:128], blob)
        with self.assertRaises(s.InvalidTag):
            s.unseal(password + "!", blob)
        with self.assertRaises(s.InvalidTag):
            s.unseal(password, blob[:-1] + bytes([blob[-1] ^ 1]))
        with self.assertRaises(ValueError):
            s.unseal(password, blob[:-1])
        snapshot = s.unseal(password, blob)
        target = {s.BASE: s.EMPTY}

        def read(addr, length):
            self.assertEqual(length, s.SIZE)
            return target[addr]

        def approve(phrase):
            return phrase

        with self.assertRaises(ValueError):
            s.restore(snapshot, b"", read, target.__setitem__, approve)
        with self.assertRaises(ValueError):
            s.restore(snapshot, fw, read, target.__setitem__, lambda _: "")
        with self.assertRaises(ValueError):
            s.restore(snapshot, fw, read, lambda *_: None, approve)
        s.restore(snapshot, fw, read, target.__setitem__, approve)
        self.assertEqual(target[s.BASE], data)
        with self.assertRaises(ValueError):
            s.restore(snapshot, fw, read, target.__setitem__, approve)

    def test_image(self):
        image = bytearray(b"\xff" * 0x1C0000)
        image[:128] = bytes(128)
        image[0:2] = bytes([0xE9, 1])
        image[23] = 1
        image[28:32] = struct.pack("<I", 80)
        image[32:36] = bytes.fromhex("3254cdab")
        image[80:98] = b"nightmatiq-gateway"
        digest = s.hashlib.sha256(image[:128]).digest()
        image[128:160] = digest

        def read(addr, length):
            return bytes(image) if addr == 0x10000 else b"\xff" * length

        with patch.object(s, "TABLE", s.hashlib.sha256(read(0x8000, 3072)).hexdigest()):
            self.assertEqual(s.fingerprint("ESP32", read), digest)
            with self.assertRaises(ValueError):
                s.fingerprint("ESP32-C3", read)
            for project in (b"lichtpfad-gateway", b"unrelated"):
                image[80:112] = project.ljust(32, b"\0")
                image[128:160] = s.hashlib.sha256(image[:128]).digest()
                if project == b"unrelated":
                    with self.assertRaises(ValueError):
                        s.fingerprint("ESP32", read)
                else:
                    self.assertEqual(s.fingerprint("ESP32", read), image[128:160])
            image[80:112] = b"nightmatiq-gateway".ljust(32, b"\0")
            image[128:160] = digest
            image[112] ^= 1
            with self.assertRaises(ValueError):
                s.fingerprint("ESP32", read)

    def test_offline_handover(self):
        import esptool

        device = MagicMock()
        device.get_flash_encryption_enabled.return_value = False
        device.read_mac.return_value = tuple(range(6))
        data = bytes(range(256)) * (s.SIZE // 256)
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(esptool, "detect_chip", return_value=device),
            patch.object(esptool, "run_stub", return_value=device),
            patch.object(esptool, "attach_flash"),
            patch.object(esptool, "read_flash", side_effect=[data, s.EMPTY, data]),
            patch.object(esptool, "write_flash") as write,
            patch.object(
                s.importlib.metadata, "version", side_effect=["51.0.1", "5.3.1"] * 2
            ),
            patch.object(s, "fingerprint", return_value=b"x" * 32),
            patch.object(s.getpass, "getpass", return_value="isolated fixture only"),
            patch(
                "builtins.input",
                return_value="RESTORE LATEST 000102030405 SOURCE OFFLINE",
            ),
        ):
            file = Path(directory) / "test.smnvs"
            with patch.object(sys, "argv", ["snapshot", "backup", "mock", str(file)]):
                s.main()
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
            write.assert_not_called()
            with patch.object(sys, "argv", ["snapshot", "restore", "mock", str(file)]):
                s.main()
            write.assert_called_once_with(device, [(s.BASE, data)])
            self.assertEqual(device._port.close.call_count, 2)
            device.hard_reset.assert_not_called()

    def test_ota(self):
        self.assertEqual(s.active_slot(lambda *_: b"\xff" * 32), 0)
        crc = zlib.crc32(struct.pack("<I", 2), 0xFFFFFFFF)
        self.assertEqual(s.active_slot(lambda *_: struct.pack("<I20xII", 2, 2, crc)), 1)
        with self.assertRaises(ValueError):
            s.active_slot(lambda *_: bytes(32))
        with self.assertRaises(ValueError):
            s.fingerprint("ESP32", lambda *_: bytes(3072))


if __name__ == "__main__":
    unittest.main()
