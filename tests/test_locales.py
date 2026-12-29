"""The two locales are one book: same blocks in the same order, same anchors."""
from __future__ import annotations

import html
import os
import pathlib
import re

import pytest

PARTS = pathlib.Path(os.environ.get(
    "PARTS_DIR", pathlib.Path(__file__).resolve().parent.parent / "parts"))
RU = (PARTS / "10-body.html").read_text(encoding="utf-8")
EN = (PARTS / "20-body-en.html").read_text(encoding="utf-8")


def blocks(text: str) -> list[tuple[str, str, str]]:
    found = []
    for tag, attrs in re.findall(r"<(h2|h3|h4|p|div|dl|figure|table|ul|ol|li|tr)\b([^>]*)>", text):
        level = re.search(r'data-level="(\d)"', attrs)
        kind = re.search(r'class="([\w-]+)', attrs)
        found.append((tag, kind[1] if kind else "", level[1] if level else ""))
    return found


def test_blocks_come_in_the_same_order() -> None:
    assert blocks(RU) == blocks(EN)


def test_anchors_and_sources_coincide() -> None:
    for pattern in (r' id="([^"]+)"', r'href="(https?://[^"]+)"', r'class="lvl">(L\d)'):
        assert re.findall(pattern, RU) == re.findall(pattern, EN)


@pytest.mark.parametrize("text", [RU, EN], ids=["ru", "en"])
def test_internal_links_and_line_notes_have_targets(text: str) -> None:
    anchors = set(re.findall(r' id="([^"]+)"', text))
    assert set(re.findall(r'href="#([^"]+)"', text)) <= anchors
    for figure in re.findall(r'<figure class="code".*?</figure>', text, re.S):
        code = re.search(r"<pre><code>(.*?)</code>", figure, re.S)
        assert code
        lines = html.unescape(code[1]).split("\n")
        for number in map(int, re.findall(r'class="at">\D*(\d+)', figure)):
            assert number <= len(lines) and lines[number - 1].strip(), (figure[:120], number)
