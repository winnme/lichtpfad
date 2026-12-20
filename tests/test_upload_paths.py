"""Simulate ESPHome outputs and authenticated HTTP without touching a gateway."""

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from boards import BOARDS


def run():
    with tempfile.TemporaryDirectory() as temp:
        sandbox = Path(temp)
        tools = sandbox / "scripts"
        tools.mkdir()
        (sandbox / "esphome").mkdir()
        for name in (
            "boards.txt",
            "boards.py",
            "lib.sh",
            "04_build_all.sh",
            "05_upload_ota.sh",
            "09_upload_usb.sh",
            "10_prepare_release.sh",
        ):
            shutil.copyfile(ROOT / "scripts" / name, tools / name)
        for name, body in (
            ("esphome", 'echo "$@"'),
            (
                "curl",
                'cat >/dev/null\ncase "$*" in *steinel/status) echo "$STATUS";; *) echo "$@" > "$LOG"; echo "${REPLY:-Update Successful!}";; esac',
            ),
            ("00_self_test.sh", "exit 0"),
            ("generate_steinel_page.py", ""),
        ):
            script = tools / name
            script.write_text("#!/bin/sh\n" + body + "\n")
            script.chmod(0o700)
        env = dict(
            os.environ,
            ESPHOME=str(tools / "esphome"),
            LOG=str(tools / "upload.log"),
            REPLY="Update Successful!",
            PATH=f"{tools}:{os.environ['PATH']}",
        )
        ota = ["bash", str(tools / "05_upload_ota.sh"), "gateway.invalid"]
        usb = ["bash", str(tools / "09_upload_usb.sh"), str(tools / "port")]
        (tools / "port").touch()

        def request(cmd, success=True):
            log = Path(env["LOG"])
            log.unlink(missing_ok=True)
            result = subprocess.run(
                cmd,
                check=False,
                env=env,
                input="example\n",
                text=True,
                capture_output=True,
            )
            assert (result.returncode == 0) == success, (cmd, result.stderr)
            assert "example" not in result.stdout + result.stderr
            if not success and env["REPLY"] == "Update Successful!":
                assert not log.exists()
            return result.stdout + (log.read_text() if log.exists() else "")

        expected = set()
        for name, board in BOARDS.items():
            config = f"lichtpfad-{name}.yaml"
            assert (ROOT / "esphome" / config).is_file()
            if name == "c3":
                shutil.copyfile(ROOT / "esphome" / config, sandbox / "esphome" / config)
            build = Path(".esphome/build") / board.folder / "build"
            path = sandbox / "esphome" / build
            (path / "config").mkdir(parents=True)
            (path / "project_description.json").write_text(
                json.dumps({"target": board.target})
            )
            options = dict.fromkeys(
                (
                    "BLE_MESH",
                    "BLE_MESH_PROVISIONER",
                    "BT_BLUEDROID_ENABLED",
                    "BLE_MESH_PB_ADV",
                    "ESP_WIFI_ENABLED",
                ),
                True,
            )
            options["ESPTOOLPY_FLASHSIZE"] = f"{board.flash_mb}MB"
            (path / "config/sdkconfig.json").write_text(json.dumps(options))
            status = {
                "release_asset_prefix": board.prefix,
                "firmware_chip_id": board.chip_id,
                "ota_slot_size": board.slot,
            }
            env["STATUS"] = json.dumps(status)
            request([*ota, name], False)
            raw = bytearray(36)
            raw[0] = 0xE9
            raw[32:36] = bytes.fromhex("3254cdab")
            raw.extend(board.prefix.encode())
            image = path / "firmware.ota.bin"
            raw[12] = board.chip_id ^ 1
            image.write_bytes(raw)
            request([*usb, name], False)
            raw[12] = board.chip_id
            image.write_bytes(raw)
            factory = bytearray(0x10000) + raw
            factory_path = path / "firmware.factory.bin"
            factory_path.write_bytes(factory)
            request([*usb, name], False)
            slot = 0x1C0000 if board.flash_mb == 4 else 0x3C0000
            records = [
                (1, 0, 0x9000, 0x2000),
                (1, 1, 0xB000, 0x1000),
                (0, 16, 0x10000, slot),
                (0, 17, 0x10000 + slot, slot),
                (1, 2, (board.flash_mb << 20) - 0x70000, 0x70000),
            ]
            for index, fields in enumerate(records):
                struct.pack_into(
                    "<HBBII", factory, 0x8000 + index * 32, 0x50AA, *fields
                )
            factory_path.write_bytes(factory)
            result = request([*ota, name])
            assert f"compile {config}" in result
            assert f"update=@{build}/firmware.ota.bin;" in result
            assert f"upload {config} --device" in request([*usb, name])
            for bad in (
                {"firmware_chip_id": 99},
                {"release_asset_prefix": "other"},
                {"ota_slot_size": 1},
            ):
                env["STATUS"] = json.dumps(status | bad)
                request([*ota, name], False)
            env["STATUS"] = json.dumps({"release_asset_prefix": board.prefix})
            request([*ota, name], name in ("c3", "wroom-32"))
            expected.update(
                f"{board.prefix}2.11.0-{kind}.bin" for kind in ("factory", "ota")
            )
        env["STATUS"] = json.dumps({"release_asset_prefix": BOARDS["c3"].prefix})
        assert "lichtpfad-gateway/build/firmware.ota.bin" in request(ota)
        env["REPLY"] = "Update Failed!"
        assert "--form" in request(ota, False)
        env["REPLY"] = "Update Successful!"
        request([*ota, "unknown"], False)
        request([*usb, "unknown"], False)
        builds = request(["bash", str(tools / "04_build_all.sh")])
        assert builds.count("compile lichtpfad-") == len(BOARDS)
        request(["bash", str(tools / "10_prepare_release.sh"), "2.11.0"])
        release = sandbox / "output/v2.11.0"
        assert {file.name for file in release.glob("*.bin")} == expected
        assert {
            line.split()[1]
            for line in (release / "SHA256SUMS").read_text().splitlines()
        } == expected
    print(f"USB, OTA, rejection and packaging passed for {len(BOARDS)} boards")


if __name__ == "__main__":
    run()
