"""Simulate local board builds and capture upload arguments without touching devices."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run():
    with tempfile.TemporaryDirectory() as temp:
        sandbox = Path(temp)
        tools = sandbox / "scripts"
        tools.mkdir()
        (sandbox / "esphome").mkdir()
        for name in ("lib.sh", "05_upload_ota.sh", "09_upload_usb.sh"):
            shutil.copyfile(ROOT / "scripts" / name, tools / name)
        for name in ("esphome", "curl"):
            script = tools / name
            script.write_text('#!/bin/sh\necho "$@"\n')
            script.chmod(0o700)
        env = dict(
            os.environ,
            ESPHOME=str(tools / "esphome"),
            PATH=f"{tools}:{os.environ['PATH']}",
        )
        ota = ["bash", str(tools / "05_upload_ota.sh"), "gateway.invalid"]
        usb = ["bash", str(tools / "09_upload_usb.sh"), str(tools / "port")]
        (tools / "port").touch()

        def request(cmd, success=True):
            result = subprocess.run(
                cmd, check=False, env=env, text=True, capture_output=True
            )
            assert (result.returncode == 0) == success, result.stderr
            if not success:
                assert "--form" not in result.stdout
            return result.stdout

        for board, folder in (
            ("wroom-32", "lichtpfad-wroom-32"),
            ("c3", "lichtpfad-gateway"),
        ):
            image = Path(".esphome/build") / folder / "build/firmware.ota.bin"
            path = sandbox / "esphome" / image
            request([*ota, board], success=False)
            path.parent.mkdir(parents=True)
            path.write_bytes(b"test")
            result = request([*ota, board])
            assert f"compile lichtpfad-{board}.yaml" in result
            assert f"update=@{image};" in result
            assert f"upload lichtpfad-{board}.yaml --device" in request([*usb, board])
        assert "lichtpfad-gateway/build/firmware.ota.bin" in request(ota)
        request([*ota, "unknown"], success=False)
        request([*usb, "unknown"], success=False)
    print(
        "Upload helpers: board selection, default C3, wrong and missing images passed"
    )


if __name__ == "__main__":
    run()
