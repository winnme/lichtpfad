"""Verify a signed local release and back up the editor before an optional OTA."""

import argparse
import getpass
import hashlib
import json
import os
import re
import time
import zlib
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests
from boards import BOARDS
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from network_snapshot import cipher, require
from requests.auth import HTTPDigestAuth

MAGIC = b"LPEDIT01"
VERSION = re.compile(
    r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-(beta|rc)\.([1-9]\d*))?", re.ASCII
)


def version(value):
    match = VERSION.fullmatch(value)
    require(match and len(value) <= 23, "Unsupported version")
    major, minor, patch, channel, number = match.groups()
    return (
        int(major),
        int(minor),
        int(patch),
        {"beta": 0, "rc": 1, None: 2}[channel],
        int(number or 0),
    )


def exclusive(path, data):
    with os.fdopen(
        os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
    ) as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    require(path.read_bytes() == data, "Read-back failed")


def sign(folder, key_path, password):
    key = serialization.load_pem_private_key(key_path.read_bytes(), password)
    require(isinstance(key, Ed25519PrivateKey), "Expected an encrypted Ed25519 key")
    manifest = (folder / "SHA256SUMS").read_bytes()
    exclusive(folder / "SHA256SUMS.sig", key.sign(manifest))


def verified_image(folder, public_key, board, target):
    version(target)
    key = serialization.load_pem_public_key(public_key.read_bytes())
    require(isinstance(key, Ed25519PublicKey), "Expected an Ed25519 public key")
    manifest = (folder / "SHA256SUMS").read_bytes()
    key.verify((folder / "SHA256SUMS.sig").read_bytes(), manifest)
    name = board.prefix + target + "-ota.bin"
    digests = [
        line[:64]
        for line in manifest.decode("ascii").splitlines()
        if line[64:] == "  " + name
    ]
    require(len(digests) == 1, "Missing or duplicate signed asset")
    image = (folder / name).read_bytes()
    require(hashlib.sha256(image).hexdigest() == digests[0], "Digest mismatch")
    board.validate_image(image)
    require(
        hashlib.sha256(image[:-32]).digest() == image[-32:], "Invalid ESP image digest"
    )
    require(
        b"winnme.lichtpfad" in image and target.encode() + b"\x00" in image,
        "Project or version mismatch",
    )
    return image


def archive(get):
    records = []
    indices = set()
    for page in range(81):
        reply = get("/api/backup?page=" + str(page))
        require(reply["version"] == 1, "Unsupported backup")
        for record in reply["records"]:
            index, data, crc = record
            require(
                type(index) is int
                and 0 <= index <= 1360
                and index not in indices
                and re.fullmatch("[0-9a-f]{54,256}", data)
                and zlib.crc32(data.encode()) == crc,
                "Invalid backup record",
            )
            indices.add(index)
            records.append(record)
    require(80 in indices, "Missing backup header")
    body = json.dumps(records, separators=(",", ":")).encode()
    return json.dumps(
        {"version": 1, "records": records, "crc": zlib.crc32(body)},
        separators=(",", ":"),
    ).encode()


def encrypt(password, data):
    salt, nonce = os.urandom(16), os.urandom(12)
    header = MAGIC + salt + nonce
    return header + cipher(password, salt).encrypt(nonce, data, header)


def decrypt(password, data):
    require(data.startswith(MAGIC) and len(data) > 52, "Wrong editor backup format")
    return cipher(password, data[8:24]).decrypt(data[24:36], data[36:], data[:36])


def ready(status, board):
    board.check_device(status)
    require(
        status["configured"]
        and status["mesh_ready"]
        and not any(
            status[field]
            for field in (
                "firmware_pending_validation",
                "busy",
                "restarting",
                "auto_update_running",
            )
        ),
        "Gateway not ready",
    )


def eligible(installed, target, channel, rollback):
    old, new = version(installed), version(target)
    require(new[3] >= {"stable": 2, "rc": 1, "beta": 0}[channel], "Channel mismatch")
    require(
        new < old if rollback else new > old, "Wrong update direction or same version"
    )


def observe(get, board, target, expected, seconds=240):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        time.sleep(3)
        try:
            status = get("/steinel/status")
            board.check_device(status)
            if (
                status["gateway_version"] != target
                or status["firmware_pending_validation"]
                or not status["mesh_ready"]
            ):
                continue
            nodes = get("/api/nodes")["nodes"]
            if (
                expected == {n["address"] for n in nodes if n["selected"]}
                and all(n["available"] for n in nodes if n["selected"])
                and status["mesh_rx_messages"] > 0
            ):
                return
        except requests.RequestException:
            continue
    raise TimeoutError("Update unconfirmed. Inspect the gateway before retrying.")


def portable_archive(get, session, base):
    """Preserve the exact encrypted archive and its device binding across OTA."""
    route = "/api/v2/config/status"
    status = get(route)
    require(status["phase"] == 0 and status["archive"] is True, "Configuration busy")
    device, network = status["device"], status["network"]
    size, revision = status["bytes"], status["revision"]
    require(
        re.fullmatch("[0-9a-f]{12}", device)
        and re.fullmatch("[0-9a-f]{32}", network)
        and type(size) is int
        and type(revision) is int
        and ((size == 0 and revision == 0) or (76 < size <= 4194304 and revision > 0)),
        "Invalid archive status",
    )
    identity = (device, network, revision, status.get("pairing", 0))
    if not size:
        return identity, b""
    blob = bytearray()
    with session.get(
        base + "/api/v2/config/export", stream=True, timeout=15, allow_redirects=False
    ) as response:
        require(response.status_code == 200, "Archive export failed")
        for chunk in response.iter_content(4096):
            require(len(blob) + len(chunk) <= size, "Oversized archive")
            blob.extend(chunk)
    require(
        len(blob) == size
        and blob[:6] == b"LPCF\x01\x00"
        and blob[8:24].hex() == network
        and int.from_bytes(blob[24:32], "little") == revision,
        "Archive header or size mismatch",
    )
    return identity, bytes(blob)


def gateway(args, image, password, passphrase):
    board = BOARDS[args.board]
    url = urlsplit(args.gateway)
    require(
        url.scheme in ("http", "https")
        and url.hostname
        and not url.username
        and not url.query
        and not url.fragment
        and url.path in ("", "/"),
        "Gateway origin required",
    )
    base = args.gateway.rstrip("/")
    with requests.Session() as session:
        session.trust_env = False
        session.auth = HTTPDigestAuth("admin", password)

        def get(route):
            for _ in range(20):
                response = session.get(base + route, timeout=10, allow_redirects=False)
                if response.status_code != 409:
                    break
                time.sleep(0.5)
            response.raise_for_status()
            require(response.status_code == 200, "Unexpected redirect")
            return response.json()

        initial = get("/steinel/status")
        ready(initial, board)
        if args.install:
            eligible(
                initial["gateway_version"], args.target, args.channel, args.rollback
            )

        def selection():
            nodes = [n for n in get("/api/nodes")["nodes"] if n["selected"]]
            require(
                nodes
                and all(n["available"] and not n["pending_controls"] for n in nodes),
                "Check selected devices",
            )
            return {n["address"] for n in nodes}

        expected = selection()
        portable = None
        if version(initial["gateway_version"])[0] >= 3:
            portable = portable_archive(get, session, base)
            if portable[1]:
                exclusive(
                    args.backup.with_suffix(args.backup.suffix + ".lpcfg"), portable[1]
                )
        raw = archive(get)
        require(
            len(raw) <= 300000 and raw == archive(get),
            "Unstable or oversized editor archive",
        )
        exclusive(args.backup, encrypt(passphrase, raw))
        require(
            decrypt(passphrase, args.backup.read_bytes()) == raw,
            "Backup verification failed",
        )
        print(
            "Encrypted editor archive verified",
            initial["gateway_version"],
            len(expected),
            "nodes",
        )
        if portable is not None:
            require(
                portable_archive(get, session, base) == portable,
                "Gateway archive changed before OTA",
            )
        if not args.install:
            return
        status = get("/steinel/status")
        ready(status, board)
        require(
            status["gateway_version"] == initial["gateway_version"]
            and selection() == expected
            and not get("/api/groups")["busy"]
            and not get("/api/operations")["busy"],
            "Gateway changed or busy",
        )
        if args.hour is not None:
            require(datetime.now().hour == args.hour, "Outside maintenance hour")
        history = args.backup.with_suffix(args.backup.suffix + ".jsonl")
        entry = {
            "board": board.name,
            "from": initial["gateway_version"],
            "to": args.target,
            "sha256": hashlib.sha256(image).hexdigest(),
            "started": int(time.time()),
        }
        exclusive(history, (json.dumps(entry) + "\n").encode())
        try:
            try:
                upload(session, base, image)
            except requests.exceptions.ReadTimeout:
                # The ESP may reboot before the final HTTP response arrives.
                # Never resend the image. Require all post-update checks below.
                print(
                    "Upload response timed out. Checking the gateway without retrying."
                )
            observe(get, board, args.target, expected)
            if portable is not None and version(args.target)[0] >= 3:
                require(
                    portable_archive(get, session, base) == portable,
                    "Gateway archive changed after OTA",
                )
            require(archive(get) == raw, "Editor records changed after OTA")
        except Exception as error:
            record_outcome(history, "unconfirmed", type(error).__name__)
            raise
        record_outcome(history, "confirmed", None)
        print("Confirmed", args.target, "and selected Mesh devices")


def record_outcome(history, result, error):
    with history.open("a") as stream:
        print(
            json.dumps(
                {"finished": int(time.time()), "result": result, "error": error}
            ),
            file=stream,
        )


def upload(session, base, image):
    response = session.post(
        base + "/update",
        files={"update": ("firmware.ota.bin", image, "application/octet-stream")},
        timeout=120,
        allow_redirects=False,
    )
    response.raise_for_status()
    require(
        response.status_code == 200 and response.text.strip() == "Update Successful!",
        "Gateway rejected upload",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    signer = commands.add_parser("sign")
    signer.add_argument("folder", type=Path)
    signer.add_argument("key", type=Path)
    unpack = commands.add_parser("decrypt")
    unpack.add_argument("backup", type=Path)
    unpack.add_argument("output", type=Path)
    check = commands.add_parser("verify")
    check.add_argument("folder", type=Path)
    check.add_argument("key", type=Path)
    check.add_argument("board", choices=BOARDS)
    check.add_argument("target")
    check.add_argument("--gateway")
    check.add_argument("--backup", type=Path)
    check.add_argument("--install", action="store_true")
    check.add_argument("--rollback", action="store_true")
    check.add_argument("--hour", type=int, choices=range(24))
    check.add_argument("--channel", choices=["stable", "rc", "beta"], default="stable")
    args = parser.parse_args()
    if args.action == "sign":
        return sign(
            args.folder, args.key, getpass.getpass("Signing passphrase: ").encode()
        )
    if args.action == "decrypt":
        return exclusive(
            args.output,
            decrypt(getpass.getpass("Archive passphrase: "), args.backup.read_bytes()),
        )
    image = verified_image(args.folder, args.key, BOARDS[args.board], args.target)
    print("Signed OTA verified", args.board, args.target)
    if args.install and not args.gateway:
        parser.error("--install requires --gateway")
    if args.gateway:
        if not args.backup:
            parser.error("--gateway requires --backup")
        password = getpass.getpass("Gateway password: ")
        phrase = getpass.getpass("New editor archive passphrase: ")
        require(
            len(phrase) >= 16 and phrase == getpass.getpass("Repeat: "),
            "Invalid archive passphrase",
        )
        gateway(args, image, password, phrase)


if __name__ == "__main__":
    main()
