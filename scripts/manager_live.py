"""Start the loopback-only read-only Manager with credentials on tmpfs."""

import getpass
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "lichtpfad_manager/tests/compose.live.yaml"


def start(docker, factory):
    if factory:
        settings = (ROOT / "esphome/lichtpfad-c3.yaml").read_text()
        credentials = dict(
            re.findall(
                r'^  factory_(username|password):\s*["\x27]?([^"\x27\s]+)',
                settings,
                re.MULTILINE,
            )
        )
        user, password = credentials["username"], credentials["password"]
    else:
        user = input("ESP user: ")
        password = getpass.getpass("ESP password: ")
    if not user or not password:
        raise SystemExit("Missing gateway credentials")
    item = {
        "project": "Live",
        "network": "ESP 192.168.1.6",
        "host": "172.30.32.18",
        "username": user,
        "password": password,
    }

    seconds = int(os.environ.get("LIVE_SECONDS", "1740"))
    if not 30 <= seconds <= 1740:
        raise SystemExit("LIVE_SECONDS must be between 30 and 1740")
    config = CONFIG.read_text().replace("timeout 1740 ", f"timeout {seconds} ").encode()
    archive = os.environ.get("LIVE_ARCHIVE")
    secret = os.environ.get("LIVE_KEY_FILE")
    payload = None
    if archive:
        password = (
            Path(secret).read_bytes().rstrip(b"\r\n")
            if secret
            else getpass.getpass("Backup passphrase: ").encode()
        )
        if (
            not 12 <= len(password) <= 512
            or Path(archive).stat().st_size > 4 * 1024 * 1024
        ):
            raise SystemExit("Invalid backup or passphrase length")
        payload = (
            len(password).to_bytes(2, "little") + password + Path(archive).read_bytes()
        )

    def compose(*args):
        return subprocess.run(
            [docker, "compose", "-f", "-", *args],
            input=config,
            stdout=subprocess.PIPE,
            check=True,
        ).stdout.strip()

    compose("config", "--quiet")
    if compose("ps", "-q", "--status", "running"):
        raise SystemExit("Live project is already running. Stop it before restarting.")
    try:
        compose("up", "-d")
        container = compose("ps", "-q", "manager").decode()
        if payload:
            subprocess.run(
                [docker, "exec", "-i", container, "python", "-m", "live_reference"],
                input=payload,
                check=True,
            )
        subprocess.run(
            [
                docker,
                "exec",
                "-i",
                container,
                "sh",
                "-ec",
                "umask 077; cat > /data/options.tmp && mv /data/options.tmp /data/options.json",
            ],
            input=json.dumps({"gateways": [item]}).encode(),
            check=True,
        )
    except BaseException:
        compose("down")
        raise
    print(
        f"Live read-only Manager on http://127.0.0.1:18100/ for up to {seconds} seconds"
    )


if __name__ == "__main__":
    start(sys.argv[1], sys.argv[2:] == ["--factory"])
