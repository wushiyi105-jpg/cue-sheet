"""用 Playwright + 本机 Edge 截取真实页面，并保存 409 冲突响应证据。

不下载 Playwright 自带 Chromium；使用系统已安装的 Edge（channel=msedge）。
截图前启动真实 uvicorn，健康检查通过后才打开页面。
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "assets" / "shots"
EVIDENCE = ROOT / "assets" / "evidence"
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"


def _get(path: str) -> bytes:
    with urllib.request.urlopen(BASE + path, timeout=15) as response:
        return response.read()


def _wait() -> None:
    for _ in range(40):
        try:
            data = json.loads(_get("/health"))
            if data.get("status") == "ok":
                return
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            pass
        time.sleep(0.5)
    raise SystemExit("服务没有在 20 秒内就绪")


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    server = subprocess.Popen([sys.executable, "-m", "cue_sheet", "web", "--port", str(PORT)],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        _wait()
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            desktop = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            page = desktop.new_page()
            shots = [
                ("/", "cue-sheet-landing-1280.png"),
                ("/app", "cue-sheet-workbench-1280.png"),
                ("/app/runs/run-today-1130", "cue-sheet-run-live-1280.png"),
                ("/app/shows/show-mist-harbor/versions/ver-mist-v2", "cue-sheet-version-draft-1280.png"),
                ("/app/shows/show-mist-harbor/versions/ver-mist-v1/roles", "cue-sheet-roles-1280.png"),
                ("/app/runs/run-dress-1129", "cue-sheet-run-done-1280.png"),
            ]
            full_pages = {"cue-sheet-version-draft-1280.png", "cue-sheet-roles-1280.png",
                          "cue-sheet-run-done-1280.png"}
            for path, name in shots:
                page.goto(BASE + path, wait_until="networkidle")
                page.screenshot(path=str(SHOTS / name), full_page=name in full_pages)

            mobile = browser.new_context(viewport={"width": 390, "height": 1400}, device_scale_factor=1)
            mpage = mobile.new_page()
            for path, name in [
                ("/app", "cue-sheet-workbench-390.png"),
                ("/app/runs/run-today-1130", "cue-sheet-run-live-390.png"),
            ]:
                mpage.goto(BASE + path, wait_until="networkidle")
                mpage.screenshot(path=str(SHOTS / name), full_page=False)
            mpage.goto(BASE + "/app/runs/not-exist", wait_until="networkidle")
            mpage.screenshot(path=str(SHOTS / "cue-sheet-404-390.png"), full_page=False)

            small = browser.new_context(viewport={"width": 360, "height": 1600}, device_scale_factor=1)
            spage = small.new_page()
            spage.goto(BASE + "/app/shows/show-mist-harbor/versions/ver-mist-v2", wait_until="networkidle")
            spage.screenshot(path=str(SHOTS / "cue-sheet-version-draft-360.png"), full_page=True)

            response = desktop.request.post(
                BASE + "/app/runs/run-today-1130/mark",
                form={"action": "done", "cue_id": "cue-v1-q05", "revision": "5", "note": "旧页面提交"},
                fail_on_status_code=False,
            )
            if response.status != 409:
                raise SystemExit(f"预期 409，实际 {response.status}")
            html = response.text().replace("<head>", f'<head><base href="{BASE}/">')
            (EVIDENCE / "conflict-409.html").write_text(html, encoding="utf-8")
            conflict = desktop.new_page()
            conflict.set_content(html, wait_until="networkidle")
            conflict.screenshot(path=str(SHOTS / "cue-sheet-conflict-409-1280.png"), full_page=False)

            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
    for path in sorted(SHOTS.glob("cue-sheet-*.png")):
        print(f"{path.name}\t{path.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
