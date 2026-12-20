"""Optional local comparison with the private Steinel source bundle."""

import base64
import csv
import hashlib
import io
import json
import os
import re
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(
    not os.getenv("LICHTPFAD_SOURCES"), reason="private reference files"
)
def test_sources_match_catalog_and_translation():
    source = Path(os.environ["LICHTPFAD_SOURCES"])
    schema = json.loads((source / "steinel-mesh-schema.json").read_bytes())
    with ZipFile(source / "Steinel+Connect_4.2.3-101.xapk") as archive:
        apk = archive.read("de.steinel.connect.apk")
    assert hashlib.sha256(apk).hexdigest() == schema["apk_sha256"]
    with ZipFile(io.BytesIO(apk)) as app:
        (strings,) = [
            name
            for name in app.namelist()
            if name.endswith("/values-de/strings.commonMain.cvr")
        ]
        words = {
            base64.b64decode(line.split(b"|")[-1]).decode()
            for line in app.read(strings).splitlines()
            if line.startswith(b"string|")
        }
    ui = (ROOT / "lichtpfad_manager/src/Portable.vue").read_text()
    for term in (
        "Grundlicht",
        "Hauptlicht",
        "Vollautomatik",
        "Dämmerungsschwelle",
        "Nachlaufzeit",
    ):
        assert term in words and term in ui
    catalog = (ROOT / "esphome/components/steinel_mesh/vendor_catalog.h").read_text()
    with (source / "steinel-mesh-vendor-properties.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 52
    for row in rows:
        number = row["Property ID (hex)"]
        assert int(number, 16) == int(row["Property ID (dec)"])
        assert (
            f'{{{number}, "{row["APK enum name"]}", "{row["Status decoder"]}"}}'
            in catalog
        )
    matrix = (ROOT / "docs/steinel-matrix.md").read_text()
    sections = re.findall(r"^\| `S\.(\w+)` \|", matrix, re.MULTILINE)
    assert len(sections) == 38
    for name in sections:
        if name in ("location", "version"):
            continue
        (table,) = [
            k
            for k in schema["tables"]
            if name.lower() in {k.lower() + suffix for suffix in ("", "s", "es")}
            or name.lower() == k.lower()[:-1] + "ies"
        ]
        columns = {
            c
            for sql in schema["tables"][table]
            for c in re.findall(r"`(\w+)`\s+(?:TEXT|INTEGER|REAL|BLOB)", sql)
        }
        assert columns
        for column in columns:
            assert f"`S.{name}.{column}`" in matrix


def test_public_vendor_matrix_matches_verified_catalog():
    """Catch catalog drift even without the private source bundle."""
    catalog = (ROOT / "esphome/components/steinel_mesh/vendor_catalog.h").read_text()
    matrix = (ROOT / "docs/mesh-matrix.md").read_text()
    entries = re.findall(r'\{(0x[\dA-F]{4}), "(\w+)", "([\w.]+)"\}', catalog)
    documented = re.findall(
        r"^\|\s*(0x[\dA-F]{4})\s*\|\s*(\w+)\s*\|\s*([\w.]+)\s*\|",
        matrix,
        re.MULTILINE,
    )
    assert len(entries) == len({row[0] for row in entries}) == 52
    assert sorted(entries) == sorted(documented)
