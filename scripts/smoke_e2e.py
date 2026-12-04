"""End-to-end browser smoke test of a RUNNING app (local container or deployed URL).

Drives a real browser (Playwright + Chrome) through all 9 pages and the live text-analysis flow,
over the real HTTP + WebSocket path. Fails on any Streamlit exception block, missing title,
missing charts/tables where the page should have them, or ANY request to another origin
(the app promises no third-party requests). Also checks the explorer search, the theme switcher
(persists across a fresh load) and phone-width layout (no page-level horizontal overflow).
Saves a screenshot per page. Needs: pip install playwright (uses the installed Google Chrome).

Usage:  python scripts/smoke_e2e.py --url http://localhost:8501 [--out reports/verification/screens]
        Streamlit Community Cloud: test the app frame, --url https://<app>.streamlit.app/~/+
        (the top-level page is Community Cloud's own wrapper around that frame).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

PAGES = {  # page -> minimum element expectations (css selector -> min count)
    "Overview": {"[data-testid='stPlotlyChart']": 1, "[data-testid='stMetric'],.lab-readout": 3},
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
        origin = "{0.scheme}://{0.netloc}".format(urlparse(url))
        # blob: URLs on the app's own origin are in-memory objects (Streamlit loads component code this way)
        page.on("request", lambda r: (not r.url.startswith(url)) and not r.url.startswith("data:")
                and not r.url.startswith("blob:" + origin + "/") and external.append(r.url))
        t0 = time.time()
        # trailing slash: on Community Cloud the app frame base ".../~/+" without it redirects to an error page
        page.goto(url + "/", wait_until="domcontentloaded")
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
                    "results_shown": body.count("Why this label"),
                    "has_highly_unsatisfied": "Highly unsatisfied" in body,
                    "has_positive": "Positive" in body,
                    "markdown_not_rendered": "![x](http://example.com/t.png) **not bold**" in body,
                    "no_external_image": page.locator("img[src*='example.com']").count() == 0,
                }
            for sel, n in expect.items():   # components load lazily over a real network; wait, don't relax
                try:
                    page.wait_for_function("([s, n]) => document.querySelectorAll(s).length >= n", arg=[sel, n],
                                           timeout=30_000)
                except Exception:  # noqa: BLE001 - recorded as a failed count below
                    pass
            r["seconds"] = round(time.time() - t1, 1)
            r["title"] = (page.locator("h1").first.inner_text() if page.locator("h1").count() else None)
            r["exceptions"] = page.locator("[data-testid='stException']").count()
            r["elements"] = {sel: page.locator(sel).count() for sel in expect}
            r["ok"] = (r["exceptions"] == 0 and bool(r["title"])
                       and all(page.locator(sel).count() >= n for sel, n in expect.items())
                       and all(v for v in r.get("analyse", {}).values() if isinstance(v, bool)))
            page.screenshot(path=str(out / f"{name.split(' ')[0].lower()}.png"), full_page=True)
            results["pages"][name] = r
        results["interactions"] = interactions(page, url)
        browser.close()
        results["mobile"] = mobile_overflow(p, url)
        results["external_requests"] = sorted(set(external))[:20]
    results["all_ok"] = (all(r["ok"] for r in results["pages"].values()) and not results["external_requests"]
                         and all(results["interactions"].values()) and not results["mobile"]["overflowing"])
    return results


def interactions(page, url: str) -> dict:
    """Explorer search narrows the list; theme switch applies and survives a fresh load of another page."""
    out = {}
    page.goto(url + "/explorer", wait_until="domcontentloaded")
    page.wait_for_selector("h1", timeout=60_000)
    wait_idle(page)
    page.get_by_placeholder("Ticket number, summary or customer comment").fill("INC0010000")
    page.keyboard.press("Enter")
    wait_idle(page)
    out["explorer_search"] = "1 of 1,000 tickets" in page.locator("[data-testid='stMain']").inner_text()

    def theme():
        return page.evaluate("document.documentElement.dataset.saTheme")

    start = theme()
    target = "Dark" if start == "light" else "Light"
    page.locator("[data-testid='stSidebar'] button").filter(has_text=target).first.click()
    try:   # the switch reloads the page; over a real network that takes seconds
        page.wait_for_function(f"document.documentElement.dataset.saTheme === '{target.lower()}'", timeout=60_000)
    except Exception:  # noqa: BLE001 - recorded as False below
        pass
    page.wait_for_selector("h1", timeout=60_000)
    wait_idle(page)
    out["theme_switch_applies"] = theme() == target.lower()
    page.goto(url + "/about", wait_until="domcontentloaded")
    page.wait_for_selector("h1", timeout=60_000)
    wait_idle(page)
    page.wait_for_timeout(800)
    out["theme_persists_on_new_page"] = theme() == target.lower()
    page.locator("[data-testid='stSidebar'] button").filter(has_text=start.capitalize()).first.click()  # restore
    try:
        page.wait_for_function(f"document.documentElement.dataset.saTheme === '{start}'", timeout=60_000)
    except Exception:  # noqa: BLE001
        pass
    wait_idle(page)
    return out


def mobile_overflow(p, url: str) -> dict:
    """Every page at 375 px: the main area must not scroll sideways (tables/charts may scroll inside)."""
    browser = p.chromium.launch(channel="chrome", headless=True, args=["--no-proxy-server"])
    page = browser.new_page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
    overflowing = []
    for slug in ("", "tracker", "recurring", "trends", "explorer", "analyse", "research", "evaluation", "about"):
        page.goto(f"{url}/{slug}", wait_until="domcontentloaded")
        page.wait_for_selector("h1", timeout=120_000)
        wait_idle(page)
        if page.evaluate("(() => { const m = document.querySelector(\"[data-testid='stMain']\");"
                         " return m.scrollWidth > m.clientWidth + 1; })()"):
            overflowing.append(slug or "overview")
    browser.close()
    return {"width": 375, "overflowing": overflowing}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8501")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "reports/verification/screens"))
    a = ap.parse_args()
    res = run(a.url.rstrip("/"), Path(a.out))
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["all_ok"] else 1)
