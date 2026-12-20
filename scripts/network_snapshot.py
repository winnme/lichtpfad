"""Offline recovery of a quiescent Lichtpfad Gateway. Never resets into the app."""

import argparse
import getpass
import hashlib
import importlib.metadata
import os
import struct
import zlib
from contextlib import ExitStack, contextmanager
from pathlib import Path

from boards import BOARDS
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

TABLE = "45e2c4086233cc7a1167262b7ad6d44288e6b131e7b7f0061ddd2438997b807d"
LARGE_TABLE = "6664b08a14a9cdc170e322823db29fbe485d87db9c4ec42759d9372028953dca"
CHIPS = {
    "ESP32" if board.target == "esp32" else f"ESP32-{board.name.upper()}": board
    for board in BOARDS.values()
}
BASE, SIZE = 0x390000, 0x70000
EMPTY = b"\xff" * SIZE
MAGIC = b"SMNVS001"
PAIR_MAGIC = b"LPPNVS01"
HEADER = struct.Struct("<8s16s12s")
PAYLOAD = struct.Struct("<6s32s")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def active_slot(read):
    slots = []
    for index in range(2):
        data = read(0x9000 + index * 4096, 32)
        seq, state, crc = struct.unpack("<I20xII", data)
        if data == b"\xff" * 32:
            continue
        require(
            0 < seq < 0xFFFFFFFF
            and state in (2, 0xFFFFFFFF)
            and zlib.crc32(data[:4], 0xFFFFFFFF) == crc,
            "Unconfirmed or damaged OTA selection",
        )
        slots.append(seq)
    return (max(slots, default=1) - 1) % 2


def fingerprint(chip, read):
    require(chip in CHIPS, "Unsupported chip")
    board = CHIPS[chip]
    table = LARGE_TABLE if board.flash_mb == 8 else TABLE
    require(hashlib.sha256(read(0x8000, 3072)).hexdigest() == table, "Layout mismatch")
    offset = 0x10000 + active_slot(read) * board.slot
    image = read(offset, board.slot)
    require(
        len(image) == board.slot
        and image[0] == 0xE9
        and image[32:36] == bytes.fromhex("3254cdab")
        and image[80:112].split(b"\0")[0]
        in (b"lichtpfad-gateway", b"nightmatiq-gateway")
        and int.from_bytes(image[12:14], "little") == board.chip_id
        and image[23] == 1
        and 1 <= image[1] <= 16,
        "Wrong gateway image",
    )
    # An OTA slot can retain unrelated bytes beyond the current image.
    end = 24
    for _ in range(image[1]):
        require(end + 8 <= len(image), "Truncated segment")
        end += 8 + struct.unpack_from("<I", image, end + 4)[0]
    end = (end // 16 + 1) * 16
    require(end + 32 <= len(image), "Truncated image")
    digest = hashlib.sha256(image[:end]).digest()
    require(digest == image[end : end + 32], "Damaged firmware")
    return digest


def cipher(password, salt):
    require(len(password) >= 16, "At least 16 characters required")
    return AESGCM(
        Scrypt(salt=salt, length=32, n=65536, r=8, p=1).derive(password.encode())
    )


def seal(password, mac, firmware, data, *, pairing=False):
    require(len(data) == SIZE and data != EMPTY, "Missing NVS")
    salt, nonce = os.urandom(16), os.urandom(12)
    header = HEADER.pack(PAIR_MAGIC if pairing else MAGIC, salt, nonce)
    return header + cipher(password, salt).encrypt(
        nonce, PAYLOAD.pack(mac, firmware) + data, header
    )


def unseal(password, blob, *, pairing=False):
    require(len(blob) == HEADER.size + PAYLOAD.size + SIZE + 16, "Wrong file size")
    header = blob[: HEADER.size]
    magic, salt, nonce = HEADER.unpack(header)
    require(magic == (PAIR_MAGIC if pairing else MAGIC), "Unknown snapshot format")
    plain = cipher(password, salt).decrypt(nonce, blob[HEADER.size :], header)
    return (*PAYLOAD.unpack_from(plain), plain[PAYLOAD.size :])


def restore(
    snapshot, firmware, read, write, confirm, base=BASE, *, device=None, pairing=False
):
    source, expected, data = snapshot
    require(expected == firmware, "Firmware slot differs from source")
    require(read(base, SIZE) == EMPTY, "Destination NVS is occupied")
    if pairing:
        require(device == source, "Pairing is for a different station MAC")
        phrase = f"PAIR BLANK {source.hex()}"
    else:
        if b"pair_v1" in data and b"LPP1" in data:
            require(
                device == source, "Device-bound archive key requires the original board"
            )
        phrase = f"RESTORE LATEST {source.hex()} SOURCE OFFLINE"
    require(confirm(phrase) == phrase, "Restore cancelled")
    write(base, data)
    require(read(base, SIZE) == data, "Verification failed. Keep gateway offline")


@contextmanager
def connect(esptool, port):
    esp = esptool.detect_chip(port=port)
    try:
        require(not esp.get_flash_encryption_enabled(), "Encrypted flash unsupported")
        esp = esptool.run_stub(esp)
        esptool.attach_flash(esp)
        esp.change_baud(460800)

        def read(offset, length):
            return esptool.read_flash(esp, offset, length, no_progress=True)

        firmware = fingerprint(esp.CHIP_NAME, read)
        base = CHIPS[esp.CHIP_NAME].nvs_offset
        yield esp, firmware, base, read
    finally:
        esp._port.close()


def verify_source(snapshot, source, destination):
    esp, firmware, base, read = source
    mac, expected, data = snapshot
    require(mac != destination, "Source and target must be different boards")
    require(bytes(esp.read_mac()) == mac, "Wrong source board")
    require(firmware == expected, "Source firmware changed")
    require(read(base, SIZE) == data, "Source state changed since backup")


def reserve(path, destination):
    # A failed or interrupted write also consumes the local handover attempt.
    with os.fdopen(
        os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
    ) as f:
        f.write(destination.hex().encode() + b"\n")
        f.flush()
        os.fsync(f.fileno())
    parent = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)


def inspect_snapshot(path, password):
    """Authenticate and classify a copy without connecting to a board."""
    with path.open("rb") as stream:
        blob = stream.read(SIZE + 128)
    pairing = blob.startswith(PAIR_MAGIC)
    source, firmware, data = unseal(password, blob, pairing=pairing)
    require(any(source) and any(firmware) and data != EMPTY, "Incomplete snapshot")
    if pairing:
        record = bytes.fromhex(password)
        require(
            len(record) == 42
            and record[:4] == b"LPP1"
            and record[4:10] == source
            and data.count(record) == 1,
            "Invalid pairing record",
        )
        return "Pairing only. No Mesh recovery. Use pair on the matching blank board."
    if path.with_suffix(path.suffix + ".handover").exists():
        return "Handover attempted. Keep both boards offline and inspect before continuing."
    return "Full NVS authenticated. Keep source offline. Compare source and firmware, use only a blank target and retire the original before startup."


def main():

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "restore", "pair", "inspect"])
    parser.add_argument("port", nargs="?")
    parser.add_argument("file", type=Path)
    parser.add_argument(
        "--source-port",
        help="Compare the original board in ROM boot mode before restore",
    )
    args = parser.parse_args()
    require(
        not args.source_port
        or (args.action == "restore" and args.source_port != args.port),
        "Invalid source port",
    )
    if args.action == "inspect":
        require(not args.port, "Inspection takes only a file")
        print(
            inspect_snapshot(
                args.file, getpass.getpass("Snapshot passphrase or pairing value: ")
            )
        )
        return
    require(args.port, "Missing serial port")
    import esptool

    receipt = args.file.with_suffix(args.file.suffix + ".handover")
    if args.action == "restore":
        require(
            not receipt.exists(),
            "Handover already attempted. Inspect both boards offline",
        )
    require(
        importlib.metadata.version("cryptography") == "51.0.1"
        and importlib.metadata.version("esptool") == "5.3.1",
        "Use the isolated scripts/requirements-snapshot.txt environment",
    )
    pairing = args.action == "pair"
    password = getpass.getpass(
        "Archive pairing value: " if pairing else "Snapshot passphrase: "
    )
    if args.action in ("restore", "pair"):
        with args.file.open("rb") as stream:
            snapshot = unseal(password, stream.read(SIZE + 128), pairing=pairing)
            if pairing:
                record = bytes.fromhex(password)
                require(
                    len(record) == 42
                    and record[:4] == b"LPP1"
                    and record[4:10] == snapshot[0]
                    and snapshot[2].count(record) == 1,
                    "Invalid pairing record",
                )
    else:
        require(not args.file.exists(), "File exists")
        require(
            len(password) >= 16 and password == getpass.getpass("Repeat: "),
            "Invalid passphrase",
        )
    with ExitStack() as stack:
        source = None
        if args.source_port:
            source = stack.enter_context(connect(esptool, args.source_port))
        esp, firmware, base, read = stack.enter_context(connect(esptool, args.port))
        destination = bytes(esp.read_mac())
        if args.action == "backup":
            blob = seal(password, bytes(esp.read_mac()), firmware, read(base, SIZE))
            with os.fdopen(
                os.open(args.file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
            ) as stream:
                stream.write(blob)
                stream.flush()
                os.fsync(stream.fileno())
            require(args.file.read_bytes() == blob, "File verification failed")
            print("Backup verified. Keep the source offline for recovery.")
        else:

            def write(addr, data):
                if not pairing:
                    if source is not None:
                        verify_source(snapshot, source, destination)
                    reserve(receipt, destination)
                esptool.write_flash(esp, [(addr, data)])

            restore(
                snapshot,
                firmware,
                read,
                write,
                lambda phrase: input(
                    f"Only for a blank test device, type {phrase}\n"
                    if pairing
                    else f"Only if the source has never run since backup, type {phrase}\n"
                ),
                base=base,
                device=destination,
                pairing=pairing,
            )
            print(
                "Pairing verified. Mesh remains unconfigured."
                if pairing
                else "NVS verified. Retire the source before starting this gateway."
            )


if __name__ == "__main__":
    try:
        main()
    except InvalidTag:
        raise SystemExit("Authentication failed") from None
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from None
