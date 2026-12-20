"""Generate one private USB build for a paired WROOM with a reserved LAN IP."""

import ipaddress
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path


def generate(address):
    ip = ipaddress.IPv4Address(address)
    if not any(
        ip in ipaddress.ip_network(n)
        for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError("Expected a private IPv4 address")
    source = Path("esphome/lichtpfad-c3.yaml").read_text()
    if any(
        source.count(marker) != 1
        for marker in (
            'factory_password: "12345678"',
            "steinel_mesh:\n",
            "web_server:\n",
            "captive_portal:",
        )
    ):
        raise ValueError("Review private profile template")
    directory = Path("output") / f"private-https-{ip}"
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    previous = os.umask(0o077)
    try:
        _write(directory, ip, source)
    finally:
        os.umask(previous)
    return directory


def _write(directory, ip, source):
    subprocess.run(
        [
            "openssl",
            "req",
            "-new",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-nodes",
            "-days",
            "365",
            "-subj",
            f"/CN={ip}",
            "-addext",
            f"subjectAltName=IP:{ip}",
            "-addext",
            "basicConstraints=critical,CA:FALSE",
            "-keyout",
            "key.pem",
            "-out",
            "gateway.pem",
        ],
        cwd=directory,
        check=True,
    )
    (directory / "secrets.yaml").write_text(
        json.dumps(
            {
                "admin": secrets.token_hex(12),
                "cert": (directory / "gateway.pem").read_text(),
                "key": (directory / "key.pem").read_text(),
            }
        )
    )
    source = re.sub(r"(?ms)^web_server:.*?(?=^binary_sensor:)", "", source).replace(
        "captive_portal:", ""
    )
    source = source.replace(
        'factory_password: "12345678"', "factory_password: !secret admin"
    ).replace(
        "steinel_mesh:\n",
        "steinel_mesh:\n  tls_certificate: !secret cert\n  tls_key: !secret key\n",
    )
    (directory / "components").symlink_to("../../esphome/components")
    (directory / "lichtpfad-c3.yaml").write_text(source)
    (directory / "gateway.yaml").write_text(
        Path("esphome/lichtpfad-wroom-32.yaml").read_text()
    )


if __name__ == "__main__":
    os.umask(0o077)
    generate(sys.argv[1])
