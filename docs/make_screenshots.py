"""Rebuild the screenshots used in the README from the sample CVs.

    python docs/make_screenshots.py

Terminal views are saved as SVG with rich's recorder (no extra tools needed).
Web pages are rendered by the Flask test client and photographed with headless
Chrome or Edge; if neither browser is found, the web screenshots are skipped.
Only the fictional sample CVs in samples/ are used.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rich.console import Console  # noqa: E402

from cv_parser import formatters as fmt  # noqa: E402
from cv_parser.cli import parse_folder, parse_one  # noqa: E402
from cv_parser.extractors import extract  # noqa: E402
from cv_parser.normalizer import normalize  # noqa: E402

OUT = ROOT / "docs" / "screenshots"
# Relative paths, so the screenshots never show where the project sits on this computer.
SAMPLES = Path("samples")
JOB = SAMPLES / "jobs" / "job_backend.txt"

BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "google-chrome", "chromium", "chromium-browser", "microsoft-edge",
]


def recorder(width: int = 110) -> Console:
    return Console(record=True, width=width, file=io.StringIO(), force_terminal=True, color_system="truecolor")


def save_svg(console: Console, name: str, title: str) -> None:
    console.save_svg(str(OUT / name), title=title)
    print("wrote", OUT / name)


def terminal_shots() -> None:
    job = JOB.read_text(encoding="utf-8")

    console = recorder()
    data = parse_one(SAMPLES / "cv_en.pdf", job).to_dict()
    fmt.print_table(data, console=console)
    save_svg(console, "cli-parse.svg", "python -m cv_parser parse samples/cv_en.pdf --match samples/jobs/job_backend.txt")

    console = recorder(150)
    fmt.print_batch_table(parse_folder(SAMPLES), console=console)
    save_svg(console, "cli-batch.svg", "python -m cv_parser batch samples")

    console = recorder(100)
    text = normalize(extract(SAMPLES / "cv_ro.pdf").text)
    fmt.print_highlighted(text, console=console)
    save_svg(console, "cli-highlight.svg", "python -m cv_parser parse samples/cv_ro.pdf --highlight")


def find_browser() -> str | None:
    for candidate in BROWSERS:
        path = candidate if Path(candidate).is_file() else shutil.which(candidate)
        if path:
            return path
    return None


def web_shots() -> None:
    browser = find_browser()
    if browser is None:
        print("no Chrome/Edge found: web screenshots skipped")
        return
    from web.app import create_app

    client = create_app().test_client()
    job = JOB.read_text(encoding="utf-8")
    pages = {
        "web-upload": client.get("/").get_data(as_text=True),
        "web-results": client.post("/", data={"sample": "cv_en.pdf", "job": job},
                                   content_type="multipart/form-data").get_data(as_text=True),
    }
    # The same results page with the "Highlighted text" tab open.
    pages["web-highlight"] = pages["web-results"].replace(
        "</body>", '<script>document.getElementById("tab-text").click()</script></body>')
    sizes = {"web-upload": "1280,900", "web-results": "1280,1450", "web-highlight": "1280,1000"}

    with tempfile.TemporaryDirectory() as tmp:
        for name, html in pages.items():
            page = Path(tmp) / f"{name}.html"
            page.write_text(html, encoding="utf-8")
            target = OUT / f"{name}.png"
            subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                            f"--window-size={sizes[name]}", f"--screenshot={target}", page.as_uri()],
                           check=True, capture_output=True, timeout=60)
            print("wrote", target)


def main() -> None:
    os.chdir(ROOT)
    OUT.mkdir(parents=True, exist_ok=True)
    terminal_shots()
    web_shots()


if __name__ == "__main__":
    main()
