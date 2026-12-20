"""Verify an exported LPCFG in a new Manager with no mounts or network."""

import getpass
import os
import subprocess
import sys
from pathlib import Path

RECOVER = """
import asyncio
import sys
import httpx
import server

async def run():
    assert not server.DATA.exists() or not list(server.DATA.iterdir())
    transport = httpx.ASGITransport(app=server.app,client=("172.30.32.2",1234))
    async with httpx.AsyncClient(transport=transport,base_url="http://manager") as client:
        response = await client.post("/api/portable/original",
            headers={"X-Steinel":"1"},content=sys.stdin.buffer.read())
        if response.status_code != 200:
            raise SystemExit("Recovery failed. Verify archive and passphrase.")
        sys.stdout.buffer.write(response.content)

asyncio.run(run())
"""


def source(name):
    value = os.getenv(name)
    if not value:
        raise SystemExit(f"Set {name} to the private input file")
    with Path(value).open("rb") as stream:
        data = stream.read(4 * 1024 * 1024 + 1)
    if not 0 < len(data) <= 4 * 1024 * 1024:
        raise SystemExit(f"Invalid size for {name}")
    return data


def main(docker, image):
    archive = source("LIVE_ARCHIVE")
    original = source("LICHTPFAD_REFERENCE")
    if not archive.startswith(b"LPCF"):
        raise SystemExit("Expected an encrypted LPCFG file")
    secret = os.getenv("LIVE_KEY_FILE")
    password = (
        Path(secret).read_bytes().rstrip(b"\r\n")
        if secret
        else getpass.getpass("Backup passphrase: ").encode()
    )
    if not 12 <= len(password) <= 512:
        raise SystemExit("Invalid password length")
    result = subprocess.run(
        [
            docker,
            "run",
            "--rm",
            "--pull=never",
            "-i",
            "--network=none",
            "--read-only",
            "--log-driver=none",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            image,
            "timeout",
            "60",
            "python",
            "-B",
            "-c",
            RECOVER,
        ],
        input=len(password).to_bytes(2, "little") + password + archive,
        stdout=subprocess.PIPE,
        timeout=90,
        check=True,
    )
    if result.stdout != original:
        raise SystemExit("Restored bytes differ from the original")
    print(
        f"Fresh Manager recovery passed: {len(archive)} encrypted bytes, {len(original)} original bytes identical"
    )


if __name__ == "__main__":
    main(*sys.argv[1:])
