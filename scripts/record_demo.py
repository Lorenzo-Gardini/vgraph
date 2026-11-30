"""Record the README media: docs/assets/{demo.gif,editor.png,node-panel.png,loop.png}.

Usage: uv run python scripts/record_demo.py

Starts `vgraph serve` on the examples, drives the editor with Playwright and writes the
images. Needs the built UI (`cd ui && npm run build`).
"""

import io
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"
PORT = 8799
URL = f"http://127.0.0.1:{PORT}/"
FRAME_EVERY = 0.15  # seconds between GIF frames
HOLD = 1.5  # seconds the last frame of each scene stays on screen
CROP = (272, 52, 1280, 800)  # drop the palette and top bar: the GIF shows canvas and node panel
MAX_GIF = 5 * 1024 * 1024
# Default to the system Chrome: Playwright's own chromium download can be blocked (e.g. by a
# TLS-intercepting proxy). Set VGRAPH_DEMO_BROWSER_CHANNEL="" to use the bundled chromium.
CHANNEL = os.environ.get("VGRAPH_DEMO_BROWSER_CHANNEL", "chrome") or None
REDACT = """
const root = %s;
new MutationObserver(() => {
  const walk = document.createTreeWalker(document, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const t = walk.currentNode;
    if (t.data.includes(root)) t.data = t.data.replaceAll(root, "");
  }
}).observe(document, { childList: true, subtree: true, characterData: true });
"""


def start_server() -> subprocess.Popen:
    cmd = [Path(sys.executable).parent / "vgraph", "serve", "examples/flows"]
    cmd += ["--graphs", "examples/graphs", "--no-browser", "--port", str(PORT)]
    proc = subprocess.Popen(cmd, cwd=ROOT)
    for _ in range(100):
        try:
            urllib.request.urlopen(URL + "api/graphs", timeout=1)
            return proc
        except OSError:
            if proc.poll() is not None:
                raise SystemExit("vgraph serve exited early") from None
            time.sleep(0.1)
    proc.terminate()
    raise SystemExit("vgraph serve did not start")


class Recorder:
    def __init__(self, page: Page):
        self.page = page
        self.frames: list[Image.Image] = []
        self.durations: list[int] = []  # milliseconds

    def snap(self, hold: float) -> None:
        img = Image.open(io.BytesIO(self.page.screenshot()))
        self.frames.append(img.crop(CROP).convert("RGB"))
        self.durations.append(int(hold * 1000))

    def film_run(self) -> None:
        """Film the run on display at its real speed until it is over, then hold the last frame."""
        chip = self.page.locator(".run-bar .chip")
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            t = time.monotonic()
            self.snap(hold=HOLD)
            if chip.text_content() not in ("pending", "running"):
                return
            time.sleep(max(0.0, FRAME_EVERY - (time.monotonic() - t)))
            self.durations[-1] = int((time.monotonic() - t) * 1000)  # a screenshot can be slow
        raise SystemExit("run did not finish")

    def save(self, path: Path) -> None:
        # One palette for all frames, so small swatches (the legend dots) keep their colour.
        w, h = self.frames[0].size
        sheet = Image.new("RGB", (w, h * len(self.frames)))
        for i, f in enumerate(self.frames):
            sheet.paste(f, (0, h * i))
        palette = sheet.quantize(255)
        frames = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in self.frames]
        frames[0].save(
            path,
            save_all=True,
            append_images=frames[1:],
            duration=self.durations,
            loop=0,
            optimize=True,
        )
        size = path.stat().st_size
        print(f"{path.relative_to(ROOT)}: {len(frames)} frames, {size / 1024:.0f} KiB")
        assert size <= MAX_GIF, f"GIF is {size} bytes, over 5 MB"


def open_graph(page: Page, name: str) -> None:
    page.select_option("select[aria-label=Graph]", name)
    page.wait_for_selector(".react-flow__node >> nth=0")
    page.wait_for_timeout(600)  # fitView animation


def start_run(page: Page, rec: Recorder | None, inputs: str) -> None:
    page.get_by_role("button", name="▶ Run").click()
    page.fill("#run-inputs", inputs)
    if rec:
        rec.snap(hold=1.2)  # show the inputs before they are submitted
    page.get_by_role("button", name="▶ Start run").click()
    page.wait_for_selector(".run-dialog", state="detached")  # the new run is on display


def inspect(page: Page, node: str) -> None:
    page.click(f'.react-flow__node[data-id="{node}"]')
    page.wait_for_selector(".node-panel")
    if page.locator(".node-panel summary").count():
        page.click(".node-panel summary")  # expand the traceback
    page.wait_for_timeout(700)  # the canvas refits around the panel


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    server = start_server()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel=CHANNEL)
            page = browser.new_page(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
            # Repo-relative paths in every rendered text, before it is ever painted: absolute
            # ones (tracebacks) would put the local home directory in the docs.
            page.add_init_script(REDACT % json.dumps(f"{ROOT}/"))
            page.goto(URL)
            page.evaluate("localStorage.clear()")  # no remembered run inputs
            open_graph(page, "ingest")
            page.screenshot(path=ASSETS / "editor.png")

            rec = Recorder(page)
            rec.snap(hold=1.0)
            start_run(page, rec, "path: examples/data/sales.csv\n")
            rec.film_run()
            start_run(page, rec, "path: examples/data/broken.csv\n")
            rec.film_run()
            inspect(page, "parse_csv")
            rec.snap(hold=3.0)
            assert str(ROOT) not in page.inner_text("body"), "unredacted local path on screen"
            page.screenshot(path=ASSETS / "node-panel.png")
            rec.save(ASSETS / "demo.gif")

            open_graph(page, "retry")
            start_run(page, None, "{}\n")
            page.wait_for_function(
                "document.querySelector('.run-bar .chip')?.textContent === 'ok'", timeout=60_000
            )
            inspect(page, "download")
            page.screenshot(path=ASSETS / "loop.png")
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


if __name__ == "__main__":
    main()
