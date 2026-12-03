"""End-to-end browser smoke test of a RUNNING app (local container or deployed URL).

Drives a real browser (Playwright + Chrome) through all 9 pages and the live text-analysis flow,
over the real HTTP + WebSocket path. Fails on any Streamlit exception block, missing title, or
missing charts/tables where the page should have them. Saves a screenshot per page.

Usage:  python scripts/smoke_e2e.py --url http://localhost:8501 [--out reports/verification/screens]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGES = {  # page -> minimum element expectations (css selector -> min count)
    "Overview": {"[data-testid='stPlotlyChart']": 1, "[data-testid='stMetric']": 3},
    "Dissatisfaction tracker": {"[data-testid='stDataFrame']": 1},
    "Recurring issues": {"[data-testid='stPlotlyChart'],[data-testid='stDataFrame']": 1},
    "Trends & anomalies": {"[data-testid='stPlotlyChart']": 1},
    "Ticket explorer": {"[data-testid='stDataFrame'],[data-testid='stSelectbox']": 1},
    "Analyse text": {"textarea": 1},
    "Real-data insights": {"[data-testid='stPlotlyChart'],[data-testid='stMetric']": 1},
    "Model evaluation": {},
    "About": {},
}
ANALYSE_INPUT = ("This is the third time my VPN has failed and nobody has fixed it. Unacceptable, escalate now!!!\n"
                 "Thank you, the engineer fixed my laptop quickly. Great service.\n"
                 "Please reset my SAP password.\n"
                 "![x](http://example.com/t.png) **not bold**")


def wait_idle(page, timeout=90):
    """Wait until Streamlit finished running the script (status widget gone)."""
    page.wait_for_timeout(600)
    end = time.time() + timeout
    while time.time() < end:
        if page.locator("[data-testid='stStatusWidget']").count() == 0:
            page.wait_for_timeout(500)
            if page.locator("[data-testid='stStatusWidget']").count() == 0:
                return
        page.wait_for_timeout(300)
    raise TimeoutError("app still running after %ss" % timeout)


def run(url: str, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    results: dict = {"url": url, "pages": {}, "console_errors": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--no-proxy-server"])
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        page.on("console", lambda m: m.type == "error" and results["console_errors"].append(m.text[:300]))
        external = []
        page.on("request", lambda r: (not r.url.startswith(url)) and not r.url.startswith("data:")
                and external.append(r.url))
        t0 = time.time()
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_selector("[data-testid='stSidebar']", timeout=120_000)
        wait_idle(page, 180)
        results["first_load_seconds"] = round(time.time() - t0, 1)
        for name, expect in PAGES.items():
            r: dict = {}
            t1 = time.time()
            page.locator("[data-testid='stSidebarNav'] a").filter(has_text=name).first.click()
            wait_idle(page)
            if name == "Analyse text":
                page.locator("textarea").first.fill(ANALYSE_INPUT)
                page.keyboard.press("Control+Enter")  # commit the text area value
                page.wait_for_timeout(400)
                page.get_by_role("button", name="Analyse").click()
                wait_idle(page, 120)
                body = page.locator("[data-testid='stMain']").inner_text()
                r["analyse"] = {
                    "results_shown": body.count("Negative probability"),
                    "has_highly_unsatisfied": "Highly unsatisfied" in body,
                    "has_positive": "Positive" in body,
                    "markdown_not_rendered": "![x](http://example.com/t.png) **not bold**" in body,
                    "no_external_image": page.locator("img[src*='example.com']").count() == 0,
                }
            r["seconds"] = round(time.time() - t1, 1)
            r["title"] = (page.locator("h1").first.inner_text() if page.locator("h1").count() else None)
            r["exceptions"] = page.locator("[data-testid='stException']").count()
            r["elements"] = {sel: page.locator(sel).count() for sel in expect}
            r["ok"] = (r["exceptions"] == 0 and bool(r["title"])
                       and all(page.locator(sel).count() >= n for sel, n in expect.items())
                       and all(v for v in r.get("analyse", {}).values() if isinstance(v, bool)))
            page.screenshot(path=str(out / f"{name.split(' ')[0].lower()}.png"), full_page=True)
            results["pages"][name] = r
        results["external_requests"] = sorted(set(external))[:20]
        browser.close()
    results["all_ok"] = all(r["ok"] for r in results["pages"].values())
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8501")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "reports/verification/screens"))
    a = ap.parse_args()
    res = run(a.url.rstrip("/"), Path(a.out))
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["all_ok"] else 1)
