"""The table of contents follows the text: checked in a real headless browser.

The page is opened in Chrome with a probe appended to it; the probe scrolls and
clicks in real time and posts what it saw to a local server. PAGE points the
tests to another build of the book, which is how the tests are shown to fail.
"""

import json
import os
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PAGE = Path(os.environ.get("PAGE", ROOT / "rag-python-advanced.html"))
CHROME = next(filter(None, (
    os.environ.get("CHROME"),
    shutil.which("google-chrome"),
    shutil.which("chromium"),
    next((p for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",)
          if Path(p).exists()), None),
)), None)

SETUP = """<script>
try { localStorage.clear(); localStorage.setItem("lang", "%s"); } catch (e) {}
</script>"""

PROBE = r"""<script>
addEventListener("load", async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const frame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  // Smooth scrolling has ended when the position holds for 200 ms.
  const rest = async () => {
    await wait(80);
    for (let same = 0, y = -1; same < 4; ) { await wait(50); same = scrollY === y ? same + 1 : 0; y = scrollY; }
    await wait(200);
  };
  const rail = document.getElementById("rail"), root = document.documentElement;
  const shown = el => el.getClientRects().length > 0;
  const here = () => { const a = [...rail.querySelectorAll("a.here")].pop(); return a || null; };
  const idOf = a => a && a.getAttribute("href").slice(1);
  const inRail = a => {
    if (!a || !shown(a)) return false;
    const r = a.getBoundingClientRect(), b = rail.getBoundingClientRect();
    return r.top >= b.top - 1 && r.bottom <= b.bottom + 1;
  };
  const link = id => rail.querySelector('a[href="#' + id + '"]');
  const out = { lang: root.dataset.lang, progress: [], scroll: {}, clicks: [], deep: null, keys: [], shifts: [], error: null };
  try {
    await document.fonts.ready;
    root.style.scrollBehavior = "auto";
    const levels = [...document.querySelectorAll(".seg [data-lvl]")];
    for (const b of levels) {
      b.click(); await frame();
      const heads = [...document.querySelectorAll("main section.chapter, main h3[id]")]
        .filter(el => shown(el) && link(el.id));
      const wrong = [], unseen = [], shifts = [];
      for (const el of heads) {
        const old = here(), oldTop = old && inRail(old) ? old.getBoundingClientRect().top : null;
        // Two positions: the heading under the top bar, then scrolled out of sight.
        for (const offset of [60, -40]) {
          scrollTo(0, el.getBoundingClientRect().top + scrollY - offset); await frame();
          // At the very bottom the last section is current even if its heading is low.
          const bottom = scrollY + innerHeight >= root.scrollHeight - 2;
          const want = (bottom ? heads.at(-1) : heads.findLast(
            h => h.getBoundingClientRect().top <= Math.max(120, innerHeight / 4))).id;
          if (idOf(here()) !== want) wrong.push([want, idOf(here())]);
        }
        const a = here();
        if (!inRail(a)) unseen.push(el.id);
        // The entry that was current must not leap when the next one takes over.
        if (oldTop !== null && shown(old)) {
          const d = Math.abs(old.getBoundingClientRect().top - oldTop);
          if (d > 160) shifts.push([el.id, Math.round(d)]);
        }
      }
      out.scroll[b.dataset.lvl] = { total: heads.length, wrong, unseen, shifts };
    }
    for (const y of [0, root.scrollHeight]) {
      scrollTo(0, y); await frame();
      out.progress.push(parseFloat(document.getElementById("progress").style.width));
    }
    for (const id of ["ch-5", "s-5-3", "ch-12", "s-9-1", "app-b", "ch-2"]) {
      link(id).click(); await rest();
      out.clicks.push([id, idOf(here()), Math.round(document.getElementById(id).getBoundingClientRect().top)]);
    }
    levels[0].click(); await frame();
    link("s-1-7").click(); await rest();
    const deep = document.getElementById("s-1-7");
    out.deep = [idOf(here()), shown(deep) ? Math.round(deep.getBoundingClientRect().top) : null];
    levels[1].click(); link("s-4-2").click(); await rest();
    for (const code of ["KeyJ", "KeyJ", "KeyK", "KeyK", "KeyK", "ArrowRight", "ArrowLeft"]) {
      dispatchEvent(new KeyboardEvent("keydown", { code, key: code, bubbles: true })); await rest();
      out.keys.push(idOf(here()));
    }
    // A long jump must not walk the menu through every chapter on the way.
    root.style.scrollBehavior = "";
    const met = new Set();
    const watch = new MutationObserver(() => met.add(idOf(here())));
    watch.observe(rail, { subtree: true, attributes: true, attributeFilter: ["class"] });
    link("ch-14").click(); await rest(); watch.disconnect();
    out.passed = [...met].filter(id => id && id !== "ch-14");
    // The title in the top bar leads back to the very start.
    met.clear(); watch.observe(rail, { subtree: true, attributes: true, attributeFilter: ["class"] });
    document.querySelector(".topbar .brand").click(); await rest(); watch.disconnect();
    out.home = [scrollY, idOf(here()), [...met].filter(id => id && id !== "ch-0")];
  } catch (e) { out.error = String(e && e.stack || e); }
  // Every chapter has been visited by now, so every chapter carries a visible tick.
  out.unticked = [...rail.querySelectorAll("ol:not(.sub) > li > a")].filter(a => {
    const tick = getComputedStyle(a.querySelector(".n"), "::after");
    return !tick.content.includes("\u2713") || tick.visibility !== "visible";
  }).map(idOf);
  out.broken = [...document.querySelectorAll('a[href^="#"]')].map(a => a.getAttribute("href"))
    .filter(h => h.length > 1 && !document.getElementById(h.slice(1)));
  await fetch("/result", { method: "POST", body: JSON.stringify(out) });
});
</script>"""


def open_page(lang, folder):
    """Run the probe in one locale and return what it saw."""
    text = PAGE.read_text(encoding="utf-8")
    text = text.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + SETUP % lang, 1)
    body, result, arrived = (text + PROBE).encode(), {}, threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path == "/" else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            if self.path == "/":
                self.wfile.write(body)

        def do_POST(self):
            result.update(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(204)
            self.end_headers()
            arrived.set()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    chrome = subprocess.Popen(
        [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-first-run",
         "--window-size=1280,800", f"--user-data-dir={folder}",
         f"http://127.0.0.1:{server.server_port}/"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert arrived.wait(90), "the probe did not finish in 90 seconds"
    finally:
        chrome.terminate()
        chrome.wait(10)
        server.shutdown()
        server.server_close()
    return result


@pytest.fixture(scope="module")
def probes(tmp_path_factory):
    if CHROME is None:
        if os.environ.get("CI"):
            pytest.fail("Chrome is missing on the CI runner, so the menu is unchecked")
        pytest.skip("Chrome is not installed")
    folder = tmp_path_factory.mktemp("rail")
    with ThreadPoolExecutor() as pool:
        runs = {lang: pool.submit(open_page, lang, folder / lang) for lang in ("ru", "en")}
        return {lang: run.result() for lang, run in runs.items()}


@pytest.fixture(params=["ru", "en"])
def probe(request, probes):
    result = probes[request.param]
    assert result["error"] is None, result["error"]
    assert result["lang"] == request.param
    return result


@pytest.mark.parametrize("level", ["1", "2", "3"])
def test_menu_marks_the_section_on_screen(probe, level):
    seen = probe["scroll"][level]
    assert seen["total"] > 50
    assert seen["wrong"] == []


@pytest.mark.parametrize("level", ["1", "2", "3"])
def test_marked_entry_stays_visible_without_leaps(probe, level):
    assert probe["scroll"][level]["unseen"] == []
    assert probe["scroll"][level]["shifts"] == []


def test_clicked_entry_becomes_current(probe):
    assert [got for _, got, _ in probe["clicks"]] == [want for want, _, _ in probe["clicks"]]
    assert all(52 < top < 121 for _, _, top in probe["clicks"]), probe["clicks"]


def test_link_to_a_hidden_section_reveals_and_reaches_it(probe):
    got, top = probe["deep"]
    assert got == "s-1-7"
    assert top is not None and 52 < top < 121


def test_keyboard_steps_through_sections(probe):
    assert probe["keys"] == ["s-4-3", "s-4-4", "s-4-3", "s-4-2", "s-4-1", "ch-5", "ch-4"]


def test_long_jump_does_not_walk_through_the_menu(probe):
    assert probe["passed"] == []


def test_progress_bar_spans_the_whole_book(probe):
    start, end = probe["progress"]
    assert start == 0
    assert end > 99


def test_visited_chapters_carry_a_visible_tick(probe):
    assert probe["unticked"] == []


def test_title_leads_to_the_start_of_the_book(probe):
    assert probe["home"] == [0, "ch-0", []]


def test_every_internal_link_has_a_target(probe):
    assert probe["broken"] == []
