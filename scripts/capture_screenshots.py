#!/usr/bin/env python3
"""Capture screenshots of the running stack with Playwright (Chromium).

Prerequisite: `docker compose up -d --build` and all services healthy.
Setup:  pip install -r scripts/requirements-screenshots.txt && python -m playwright install chromium
Run:    python scripts/capture_screenshots.py
Writes PNGs to docs/screenshots/. Uses only synthetic demo personas; no real data.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
BASE = os.environ.get("WEB_BASE", "http://localhost:3041")
SIGNIN_ROLE = os.environ.get("SIGNIN_ROLE", "admin")

PAGES = [
    ("01-dashboard.png", "/"),
    ("02-primary-workflow.png", "/workflow"),
    ("03-approval-gate.png", "/approvals"),
    ("04-audit.png", "/audit"),
    ("05-glossary.png", "/kb/glossary"),
    ("06-tools-frameworks.png", "/kb/tools"),
    ("07-explain-code.png", "/kb/code"),
    ("08-api-reference.png", "/kb/api"),
    ("09-check-understanding.png", "/kb/check"),
]
SWAGGER = ("10-swagger.png", "/docs")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(BASE + "/", wait_until="networkidle")
        page.locator("button.persona", has=page.locator(f".role-chip.role-{SIGNIN_ROLE}")).first.click()
        page.wait_for_selector(".sidebar, nav", timeout=15000)
        page.wait_for_timeout(800)
        for name, path in PAGES:
            page.goto(BASE + path, wait_until="networkidle")
            page.wait_for_timeout(1200)  # let entrance animations settle
            page.screenshot(path=str(OUT / name), full_page=True)
            print(f"captured {name} <- {path}")
        page.goto(BASE + SWAGGER[1], wait_until="networkidle")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(OUT / SWAGGER[0]), full_page=False)
        print(f"captured {SWAGGER[0]} <- {SWAGGER[1]}")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
