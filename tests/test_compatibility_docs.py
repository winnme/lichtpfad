"""Validate the public entry points, brand assets and hardware documentation."""

import re
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = ("README.md", "README_DE.md", "README_FR.md", "README_PL.md")
CURRENT = "https://github.com/winnme/lichtpfad"
BANNER = "docs/images/lichtpfad.svg"
SCREEN = "docs/images/steinel-web-interface.png"
LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def check_links(path, text):
    links = LINK.findall(text)
    for target in links:
        if target.startswith(("https://", "http://", "#")):
            continue
        file = (ROOT / path).parent / target.split("#", 1)[0]
        assert file.exists(), f"{path}: broken link to {target}"
    return links


def device_rows(path):
    section = re.search(
        r"^#{2,3} (?:Supported devices|Devices and compatibility)\n(.*?)(?=^#{1,3} |\Z)",
        read(path),
        re.MULTILINE | re.DOTALL,
    )
    assert section, f"{path}: missing device list"
    lines = section.group(1).splitlines()
    rows = [line[2:] for line in lines if line.startswith("- ")]
    if not rows:
        rows = [line.split("|")[1].strip() for line in lines if line.startswith("| ")][
            1:
        ]
    return rows


def check_readmes():
    destinations = {
        BANNER,
        SCREEN,
        "demo/README.md",
        "http://127.0.0.1:8765/",
        "docs/DEVICE_COMPATIBILITY.md",
        "docs/guide.md",
        "docs/migration.md",
        "docs/esp32-2.9.0.md",
        "docs/mesh-api-v2.md",
        "docs/mesh-matrix.md",
        "lichtpfad_manager/README.md",
        "CHANGELOG.md",
        "LICENSE",
        "https://web.esphome.io/",
        CURRENT + "/releases/latest",
        CURRENT + "/issues",
    }
    source = None
    for name in LANGUAGES:
        text = read(name)
        links = check_links(name, text)
        assert set(LANGUAGES) - {name} <= set(links), name
        assert destinations <= set(links), (name, destinations - set(links))
        assert re.findall(r"^!\[.*?\]\((.+?)\)", text, re.MULTILINE) == [
            BANNER,
            SCREEN,
        ], name
        assert text.count("# Lichtpfad\n") == 1, name
        for detail in (
            "node demo/serve.cjs",
            "ESP32-C3",
            "ESP32-WROOM-32",
            "4 Mo" if name == "README_FR.md" else "4 MB",
            "-factory.bin",
            "-ota.bin",
            "12345678",
            "admin",
            "Home Assistant",
            "Lichtpfad Manager",
            "2.12.1",
        ):
            assert detail in text, (name, detail)
        # Keep the original copyright and a single source link in the closing credit.
        credits = text.rsplit("\n## ", 1)[1]
        assert "fork" in credits.lower() and "GPL-3.0-only" in credits, name
        notice = re.search(r"Copyright \(C\) 2026 ([^.]+)\.", credits)
        assert notice and notice[1] in credits[: notice.start()], name
        upstream = [
            url
            for url in links
            if url.startswith("https://github.com/")
            and not url.startswith(CURRENT + "/")
        ]
        assert len(upstream) == 1 and upstream[0] in LINK.findall(credits), name
        if source is None:
            source = (upstream[0], notice[1])
        assert source == (upstream[0], notice[1]), name


def check_brand():
    mark = read("lichtpfad_manager/src/lichtpfad.svg")
    icon = (ROOT / "lichtpfad_manager/icon.png").read_bytes()
    assert icon[:8] == b"\x89PNG\r\n\x1a\n"
    assert icon[16:24] == (128).to_bytes(4, "big") * 2
    banner = read(BANNER)
    page = read("esphome/components/steinel_mesh/steinel_page.html")
    for svg in (mark, banner):
        root = ElementTree.fromstring(svg)
        assert root.tag == "{http://www.w3.org/2000/svg}svg"
        assert all(e.get("href", "#").startswith("#") for e in root.iter())
    for shape in mark.strip().splitlines()[1:-1]:
        assert shape.strip() in banner and shape.strip() in page, shape
    assert "Lichtpfad" in page and "Lichtpfad" in read("repository.yaml")
    for path in ("config.yaml", "src/App.vue", "README.md", "index.html"):
        assert "Lichtpfad Manager" in read("lichtpfad_manager/" + path), path


def run():
    check_readmes()
    check_brand()
    expected = device_rows("docs/DEVICE_COMPATIBILITY.md")
    assert len(expected) == 6
    for path in ("CHANGELOG.md", "docs/releases/v2.0.0.md"):
        assert device_rows(path) == expected, path
    guide = read("docs/guide.md")
    check_links("docs/guide.md", guide)
    check_links("docs/migration.md", read("docs/migration.md"))
    for path in ("docs/brand.md", "lichtpfad_manager/README.md", "demo/README.md"):
        check_links(path, read(path))
    for detail in (
        "2026.12.1",
        "303a:1001",
        "/dev/ttyACM0",
        "60 seconds",
        "2025.7",
        "SHA-256",
        "target_entities",
        "window.lichtpfadEntities",
        "?v=290",
        "make check",
        "make build size-report",
        "winnme.lichtpfad",
        "esphome/components/steinel_mesh/",
    ):
        assert detail in guide, detail
    for config in ("lichtpfad-c3.yaml", "lichtpfad-wroom-32.yaml"):
        assert "esphome compile esphome/" + config in guide
        assert (ROOT / "esphome" / config).is_file()
    for path in re.findall(r"\bscripts/[\w.]+", guide):
        assert (ROOT / path).is_file(), path
    print(
        "Lichtpfad: four languages, credits, brand, links, device lists and setup passed"
    )


if __name__ == "__main__":
    run()
