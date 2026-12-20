"""Rotate a gateway admin credential after installing a private USB profile."""

import argparse
import getpass
import ipaddress
import json
import logging
import os
import secrets
import stat
import time
from pathlib import Path

import httpx

import gateway_config


def reserve(directory, replacement):
    path = directory / "rotation.json"
    with os.fdopen(
        os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
    ) as stream:
        json.dump({"admin": replacement}, stream)
        stream.flush()
        os.fsync(stream.fileno())
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def rotate(directory, current, *, verify_only=False):
    if (
        directory.is_symlink()
        or stat.S_IMODE(directory.stat().st_mode) != 0o700
        or directory.stat().st_uid != os.getuid()
    ):
        raise ValueError
    host = ipaddress.IPv4Address(directory.name.removeprefix("private-https-"))
    if not any(
        host in ipaddress.ip_network(n)
        for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError
    item = {
        "host": str(host),
        "username": "admin",
        "https": True,
        "certificate": (directory / "gateway.pem").read_text(),
    }
    if not item["certificate"].strip():
        raise ValueError
    if verify_only:
        replacement = json.loads((directory / "rotation.json").read_text())["admin"]
    else:
        replacement = secrets.token_hex(24)
        with gateway_config.client_connection(
            item | {"password": current}, 8
        ) as client:
            client.get("/api/v2/release").raise_for_status()
            reserve(directory, replacement)
            try:
                client.post(
                    "/steinel/password",
                    data={"password": replacement, "confirmation": replacement},
                ).raise_for_status()
            except httpx.TransportError:
                # The device may already be rebooting. Never repeat the write.
                pass
        time.sleep(6)
    for attempt in range(12):
        if attempt:
            time.sleep(3)
        try:
            with gateway_config.client_connection(
                item | {"password": replacement}, 4
            ) as client:
                result = client.get("/api/v2/release")
                result.raise_for_status()
                if result.json().get("locked") is False:
                    return
        except httpx.TransportError:
            continue
    raise ValueError


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    try:
        rotate(
            args.profile,
            None if args.verify_only else getpass.getpass("Current gateway password: "),
            verify_only=args.verify_only,
        )
    except (OSError, ValueError, TypeError, KeyError, httpx.HTTPError):
        raise SystemExit(
            "Unconfirmed. Keep both credentials and check rotation.json with --verify-only."
        ) from None
    print("New administrator credential verified. Store rotation.json securely.")
