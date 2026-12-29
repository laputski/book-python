"""The site icons: every icon the page refers to exists and gets deployed."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEAD = (ROOT / "parts/00-head.html").read_text(encoding="utf-8")
LINKS = re.findall(r'<link rel="(?:apple-touch-)?icon" href="([^"]+)"', HEAD)
SIGNATURES = {".ico": b"\x00\x00\x01\x00", ".svg": b"<svg", ".png": b"\x89PNG"}


def test_every_icon_exists_and_has_its_format():
    assert sorted(Path(link).suffix for link in LINKS) == [".ico", ".png", ".svg"]
    for link in LINKS:
        data = (ROOT / link).read_bytes()
        assert data.startswith(SIGNATURES[Path(link).suffix]), link


def test_icons_are_deployed_next_to_the_page():
    deploy = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
    assert "cp -R assets dist/assets" in deploy


def test_mark_in_the_top_bar_repeats_the_favicon():
    icon = (ROOT / "assets/favicon.svg").read_text(encoding="utf-8")
    cells = [name.replace("x", "") for name in re.findall(r'class="(\w)"', icon)]
    mark = re.search(r'<span class="mark".*?</span>', HEAD).group(0)
    assert len(cells) == 9
    assert [name.lower() for name in re.findall(r'<i(?: data-s="(\w)")?></i>', mark)] == cells
