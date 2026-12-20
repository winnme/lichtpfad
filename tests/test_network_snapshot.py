import importlib.util
import os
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
sys.path.insert(0, str(Path(spec.origin).parent))
spec.loader.exec_module(s)
sys.path.pop(0)


class Snapshot(unittest.TestCase):
    def test_offline_inspection_checks_integrity_and_handover(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "copy"
            password = os.urandom(18).hex()
            blob = s.seal(password, b"source", os.urandom(32), bytes(s.SIZE))
            path.write_bytes(blob)
            self.assertIn("Full NVS", s.inspect_snapshot(path, password))
            path.with_suffix(".handover").touch()
            self.assertIn("Handover attempted", s.inspect_snapshot(path, password))
            path.write_bytes(blob[:-1] + bytes([blob[-1] ^ 1]))
            with self.assertRaises(s.InvalidTag):
                s.inspect_snapshot(path, password)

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

    def test_pairing_empty_target_and_mac_guard(self):
        mac = bytes(range(6))
        record = b"LPP1" + mac + os.urandom(32)
        data = (b"pair_v1" + record).ljust(s.SIZE, b"\xff")
        firmware = os.urandom(32)
        sealed = s.seal(record.hex(), mac, firmware, data, pairing=True)
        with self.assertRaises(ValueError):
            s.unseal(record.hex(), sealed)
        pair = s.unseal(record.hex(), sealed, pairing=True)
        target = {s.BASE: s.EMPTY}

        def apply(device, fw=firmware, pairing=True):
            s.restore(
                pair,
                fw,
                lambda a, n: target[a],
                target.__setitem__,
                lambda prompt: prompt,
                device=device,
                pairing=pairing,
            )

        with self.assertRaises(ValueError):
            apply(mac[::-1])
        with self.assertRaises(ValueError):
            apply(mac[::-1], pairing=False)
        with self.assertRaises(ValueError):
            apply(mac, bytes(32))
        self.assertEqual(target[s.BASE], s.EMPTY)
        apply(mac)
        self.assertEqual(target[s.BASE], data)
        with self.assertRaises(ValueError):
            apply(mac)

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

    def test_board_layouts(self):
        import esptool

        for chip, board in s.CHIPS.items():
            rom = esptool.targets.CHIP_DEFS[board.target]
            self.assertEqual((rom.CHIP_NAME, rom.IMAGE_CHIP_ID), (chip, board.chip_id))
            slot = 0x3C0000 if board.flash_mb == 8 else 0x1C0000
            image = bytearray(slot)
            image[:2] = bytes([0xE9, 1])
            image[12] = board.chip_id
            image[23] = 1
            image[28] = 80
            image[32:36] = bytes.fromhex("3254cdab")
            image[80:97] = b"lichtpfad-gateway"
            digest = s.hashlib.sha256(image[:128]).digest()
            image[128:160] = digest
            table = bytes(3072)
            for index in range(2):
                seq = struct.pack("<I", index + 1)
                metadata = struct.pack("<4s20xII", seq, 2, zlib.crc32(seq, 0xFFFFFFFF))
                flash = {
                    0x8000: table,
                    0x9000: metadata,
                    0xA000: b"\xff" * 32,
                    0x10000 + index * slot: image,
                }

                def read(addr, length, flash=flash):
                    self.assertEqual(length, len(flash[addr]))
                    return flash[addr]

                with self.assertRaisesRegex(ValueError, "Layout mismatch"):
                    s.fingerprint(chip, read)
                key = "LARGE_TABLE" if board.flash_mb == 8 else "TABLE"
                with patch.object(s, key, s.hashlib.sha256(table).hexdigest()):
                    self.assertEqual(s.fingerprint(chip, read), digest)

    @unittest.skipUnless(os.getenv("CHECK_FACTORY_IMAGES"), "Run after make build")
    def test_factory_recovery(self):
        for chip, board in s.CHIPS.items():
            with self.subTest(chip=chip):
                board.check_build()
                raw = (board.build / "firmware.factory.bin").read_bytes()
                flash = raw.ljust(board.flash_mb << 20, b"\xff")
                digest = s.fingerprint(
                    chip, lambda addr, size, data=flash: data[addr : addr + size]
                )
                self.assertEqual(
                    digest, (board.build / "firmware.ota.bin").read_bytes()[-32:]
                )

    @unittest.skipUnless(os.getenv("CHECK_FACTORY_IMAGES"), "Run after make build")
    def test_factory_pairing(self):
        import subprocess

        import esptool

        root = Path(__file__).resolve().parents[1]
        with patch.object(
            sys,
            "path",
            [str(root / "scripts"), str(root / "lichtpfad_manager"), *sys.path],
        ):
            import lpcfg
            import manager_pair

            password = os.urandom(24)
            raw = subprocess.check_output(
                ["node", root / "lichtpfad_manager/tests/example.mjs"]
            )
            archive = lpcfg.encode(raw, password)
            mac = bytes(range(6))
            for chip, board in s.CHIPS.items():
                with (
                    self.subTest(chip=chip),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    folder = Path(directory) / "out"
                    manager_pair.generate(board, mac.hex(), archive, password, folder)
                    with self.assertRaises(FileExistsError):
                        manager_pair.generate(
                            board, mac.hex(), archive, password, folder
                        )
                    self.assertEqual(
                        {f.name for f in folder.iterdir()},
                        {"archive_pairing.txt", "pair.lppnvs"},
                    )
                    self.assertFalse(
                        any(f.stat().st_mode & 0o077 for f in folder.iterdir())
                    )
                    key = (folder / "archive_pairing.txt").read_text().strip()
                    record = bytes.fromhex(key)
                    self.assertTrue(record[:26] == b"LPP1" + mac + archive[8:24])
                    bundle = folder / "pair.lppnvs"
                    self.assertFalse(record in bundle.read_bytes())
                    flash = bytearray(
                        (board.build / "firmware.factory.bin")
                        .read_bytes()
                        .ljust(board.flash_mb << 20, b"\xff")
                    )
                    esp = MagicMock()
                    esp.CHIP_NAME = chip
                    esp.get_flash_encryption_enabled.return_value = False
                    esp.read_mac.return_value = mac

                    def write(_esp, parts, flash=flash, board=board):
                        ((offset, data),) = parts
                        self.assertEqual(offset, board.nvs_offset)
                        self.assertEqual(len(data), s.SIZE)
                        flash[offset : offset + s.SIZE] = data

                    with (
                        patch.object(esptool, "detect_chip", return_value=esp),
                        patch.object(esptool, "run_stub", return_value=esp),
                        patch.object(esptool, "attach_flash"),
                        patch.object(
                            esptool,
                            "read_flash",
                            side_effect=lambda _esp, a, n, no_progress, flash=flash: (
                                bytes(flash[a : a + n])
                            ),
                        ),
                        patch.object(
                            esptool, "write_flash", side_effect=write
                        ) as writes,
                        patch.object(
                            s.importlib.metadata,
                            "version",
                            side_effect=["51.0.1", "5.3.1"] * 2,
                        ),
                        patch.object(s.getpass, "getpass", return_value=key),
                        patch("builtins.input", return_value="PAIR BLANK " + mac.hex()),
                        patch.object(
                            sys, "argv", ["snapshot", "pair", "mock", str(bundle)]
                        ),
                    ):
                        s.main()
                        self.assertTrue(flash[board.nvs_offset :].count(record) == 1)
                        with self.assertRaisesRegex(ValueError, "occupied"):
                            s.main()
                        self.assertEqual(writes.call_count, 1)
                        esp.hard_reset.assert_not_called()

    def test_offline_handover(self):
        for chip, base in (("ESP32-C3", 0x390000), ("ESP32-C6", 0x790000)):
            with self.subTest(chip=chip):
                self.check_handover(chip, base)

    def check_handover(self, chip, base):
        import esptool

        device = MagicMock()
        device.CHIP_NAME = chip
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
            write.assert_called_once_with(device, [(base, data)])
            self.assertEqual(device._port.close.call_count, 2)
            device.hard_reset.assert_not_called()

    def test_handover_guards_and_interruption(self):
        esp = MagicMock()
        esp.read_mac.return_value = b"source"
        fw = os.urandom(32)
        data = os.urandom(s.SIZE)
        snapshot = (b"source", fw, data)
        read = MagicMock(return_value=data)
        source = (esp, fw, s.BASE, read)
        s.verify_source(snapshot, source, b"target")
        read.assert_called_once_with(s.BASE, s.SIZE)
        with self.assertRaisesRegex(ValueError, "different boards"):
            s.verify_source(snapshot, source, b"source")
        with self.assertRaisesRegex(ValueError, "firmware changed"):
            s.verify_source(snapshot, (esp, bytes(32), s.BASE, read), b"target")
        read.return_value = data[:-1]
        with self.assertRaisesRegex(ValueError, "state changed"):
            s.verify_source(snapshot, source, b"target")
        esp.read_mac.return_value = b"other!"
        with self.assertRaisesRegex(ValueError, "Wrong source"):
            s.verify_source(snapshot, source, b"target")

        with tempfile.TemporaryDirectory() as folder:
            receipt = Path(folder) / "transfer"
            target = {s.BASE: s.EMPTY}

            def interrupted(addr, payload):
                s.reserve(receipt, b"target")
                target[addr] = payload[:512] + s.EMPTY[512:]
                raise OSError("power failure")

            with self.assertRaises(OSError):
                s.restore(snapshot, fw, lambda a, n: target[a], interrupted, str)
            self.assertEqual(receipt.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                s.reserve(receipt, b"second")
            with self.assertRaisesRegex(ValueError, "occupied"):
                s.restore(snapshot, fw, lambda a, n: target[a], interrupted, str)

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
