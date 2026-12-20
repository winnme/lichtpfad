"""Generate offline credentials for a blank ESP. Never access a serial device."""

import getpass
import os
import re
import subprocess
import tempfile
from pathlib import Path

import network_snapshot
from boards import BOARDS, ROOT


def generate(board, device, blob, password, destination):
    import lpcfg

    if not re.fullmatch(r"[a-fA-F0-9]{12}", device):
        raise ValueError("PAIR_MAC must be 12 hex digits")
    mac = bytes.fromhex(device)
    if not any(mac) or mac[0] & 1:
        raise ValueError("Invalid station MAC")
    if destination.resolve().is_relative_to(ROOT):
        raise ValueError("Keep the pairing files outside the repository")
    lpcfg.decode(blob, password)
    if not any(blob[8:24]):
        raise ValueError("Missing Mesh UUID")
    board.check_build()
    firmware = board.check_image()
    if b"pair_v1" not in firmware:
        raise ValueError("Build a pairing-capable firmware first")
    cache = (board.build / "CMakeCache.txt").read_text()
    (python,) = re.findall(r"^PYTHON:[^=]+=(.+)$", cache, re.MULTILINE)
    record = b"LPP1" + mac + blob[8:24] + os.urandom(16)
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=destination) as folder:
        work = Path(folder)
        (work / "pair.csv").write_text(
            "key,type,encoding,value\nlpcfg_v1,namespace,,\npair_v1,data,hex2bin,"
            + record.hex()
            + "\n"
        )
        subprocess.run(
            [
                python,
                "-m",
                "esp_idf_nvs_partition_gen",
                "generate",
                "pair.csv",
                "nvs.bin",
                "0x70000",
            ],
            cwd=work,
            check=True,
            capture_output=True,
            timeout=30,
        )
        image = work / "nvs.bin"
        content = image.read_bytes()
        if len(content) != 0x70000 or content.count(record) != 1:
            raise ValueError("NVS verification failed")
        credential = work / "archive_pairing.txt"
        credential.write_text(record.hex() + "\n")
        sealed = work / "pair.lppnvs"
        sealed.write_bytes(
            network_snapshot.seal(
                record.hex(), mac, firmware[-32:], content, pairing=True
            )
        )
        if network_snapshot.unseal(record.hex(), sealed.read_bytes(), pairing=True) != (
            mac,
            firmware[-32:],
            content,
        ):
            raise ValueError("Pairing readback failed")
        for path in (sealed, credential):
            path.chmod(0o600)
            path.rename(destination / path.name)


def main():
    board = BOARDS[os.environ["PAIR_BOARD"]]
    device = os.environ["PAIR_MAC"]
    destination = Path(os.environ["PAIR_OUTPUT"]).expanduser()
    blob = Path(os.environ["PAIR_ARCHIVE"]).read_bytes()
    keyfile = os.getenv("PAIR_KEY_FILE")
    password = (
        Path(keyfile).read_bytes().rstrip(b"\r\n")
        if keyfile
        else getpass.getpass("Backup passphrase: ").encode()
    )
    generate(board, device, blob, password, destination)
    print(
        f"Blank {board.name} only. NVS offset {board.nvs_offset:#x}, size 0x70000. No hardware accessed."
    )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        raise SystemExit(
            f"Pairing generation failed ({type(error).__name__}). Check inputs, build and new output directory."
        ) from None
