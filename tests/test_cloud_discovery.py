"""The Steinel client belongs exclusively to the Manager."""

import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "scripts"))
from boards import BOARDS


def verify(name, data):
    for marker in (
        b"steinel.de",
        b"/steinel/discover",
        b"/steinel/install",
        b"force_full_personal_sync",
        b"/project/network/",
        b"cloud_get_",
        b"/steinel/import",
        b"flashjsonreader",
    ):
        if marker in data.lower():
            raise ValueError(f"{name} contains forbidden cloud marker {marker!r}")


for path in (root / "esphome/components/steinel_mesh").iterdir():
    if path.suffix in {".cpp", ".h", ".html", ".js"}:
        verify(path.name, path.read_bytes())
if "--source-only" not in sys.argv:
    for board in BOARDS.values():
        verify(board.name, board.check_image())
print("Firmware cloud isolation checks passed")
