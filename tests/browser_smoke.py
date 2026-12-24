"""Exercise a fresh temporary demo in headless Chromium, without external services."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def exercise(url):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(viewport={"width": 1360, "height": 940})
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        expect(page.locator(".cite")).to_have_count(3)
        expect(page.locator("#metrics tr")).to_have_count(3)
        if os.getenv("FOLIO_CAPTURE") == "1":
            page.screenshot(path="docs/folio.png")
        page.get_by_role("button", name="Open source 1").click()
        expect(page.locator("#body")).to_contain_text("VPN")
        page.locator("#full").click()
        expect(page.locator("#sourceTitle")).to_have_text("Security Handbook")
        page.keyboard.press("Escape")
        for width in (320, 390, 768, 1280):
            page.set_viewport_size({"width": width, "height": 850})
            assert page.evaluate("document.body.scrollWidth <= innerWidth"), width
            if width <= 390:
                assert page.locator("#comparison .scroll").evaluate(
                    "e=>e.scrollWidth<=e.clientWidth"
                ), width
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("#file").set_input_files(
            {
                "name": "brief.md",
                "mimeType": "text/markdown",
                "buffer": b"Yarrow release ships Friday. <strong>Raw text</strong>",
            }
        )
        expect(page.locator("#count")).to_have_text("10")
        page.locator("#mode").select_option("BM25")
        page.locator("#q").fill("Yarrow release")
        page.locator("#submit").click()
        expect(page.locator("#text")).to_contain_text("Friday")
        page.locator("#details").click()
        page.locator("#test").fill("When is Yarrow shipping?")
        page.locator("#target").select_option(label="brief.md")
        page.locator("#save").click()
        expect(page.locator("#ranks tr")).to_have_count(13)
        page.locator("#run").click()
        expect(page.locator("#note")).to_contain_text("Evaluation completed")
        with page.expect_download() as download:
            page.locator("#download").click()
        report = json.loads(download.value.path().read_text())
        assert len(report["cases"]) == 13
        assert all(r["ranks"]["13"] == 1 for r in report["results"])
        page.locator('nav a[href="#/documents"]').click()
        page.locator("#library .source").last.click()
        expect(page.locator("#body")).to_contain_text("<strong>")
        expect(page.locator("#body strong")).to_have_count(0)
        page.locator("#close").click()
        page.once("dialog", lambda dialog: dialog.accept())
        page.get_by_role("button", name="Delete brief.md").click()
        expect(page.locator("#count")).to_have_text("9")
        expect(page.locator("#ranks tr")).to_have_count(12)
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(
            os.environ,
            FOLIO_ENV="development",
            FOLIO_DB=str(Path(tmp) / "browser.db"),
            FOLIO_PASSWORD="",
            OPENAI_API_KEY="",
        )
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        url = "http://127.0.0.1:" + port
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app:app", "--port", port, "--no-access-log"], env=env
        )
        try:
            for _ in range(150):
                try:
                    with urllib.request.urlopen(url + "/readyz", timeout=1):
                        break
                except OSError:
                    time.sleep(0.2)
            else:
                raise RuntimeError("Test server did not start")
            exercise(url)
            print("Chromium workflow passed")
        finally:
            proc.terminate()
            proc.wait(timeout=10)
