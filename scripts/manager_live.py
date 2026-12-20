"""Start the loopback-only read-only Manager with credentials on tmpfs."""

import getpass
import json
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

    def compose(*args):
        return subprocess.run(
            [docker, "compose", "-f", "-", *args],
            input=CONFIG.read_bytes(),
            stdout=subprocess.PIPE,
            check=True,
        ).stdout.strip()

    compose("config", "--quiet")
    if compose("ps", "-q", "--status", "running"):
        raise SystemExit("Live project is already running. Stop it before restarting.")
    try:
        compose("up", "-d")
        container = compose("ps", "-q", "manager").decode()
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
    print("Live read-only Manager on http://127.0.0.1:18100/ for up to 29 minutes")


if __name__ == "__main__":
    start(sys.argv[1], sys.argv[2:] == ["--factory"])
