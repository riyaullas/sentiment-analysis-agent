"""End-to-end browser smoke test of a RUNNING app (local server, container or Streamlit Community Cloud).

Drives a real browser (Playwright + Chrome) through all 9 pages and the live text-analysis flow,
over the real HTTP + WebSocket path. Fails on any Streamlit exception block, missing title,
missing charts/tables where the page should have them, or any request from the app to another
origin. Also checks the explorer search, the theme switcher (persists across a fresh load) and
phone-width layout (no page-level horizontal overflow). Saves a screenshot per page.
Needs: pip install -r requirements-smoke.txt (uses the installed Google Chrome).

Usage:  python scripts/smoke_e2e.py --url http://localhost:8501 [--out reports/verification/screens]
        python scripts/smoke_e2e.py --url https://<app>.streamlit.app

Community Cloud: always pass the public top-level URL. Its page is the platform's wrapper, which embeds
the app in an iframe at /~/+/. The frame URL is not a stable entry point (it answered HTTP 400 for a while after a
wake-up on 2026-12-05, and 200 later), so the script opens the top-level page, finds that frame and runs every
check inside it. A sleeping app is woken with the platform's own button,
and the wrapper's loading screens are waited out, not reported as app failures.

Requests to other origins are classified by where they come from:
  * app_external_requests     - made by the app document. Any entry fails the run, with one exception:
  * platform_telemetry        - on Community Cloud only, the two telemetry endpoints the platform injects into
                                the app frame although .streamlit/config.toml disables usage statistics
                                (listed in PLATFORM_TELEMETRY_HOSTS; reported, not failed);
  * wrapper_external_hosts    - made by the Community Cloud wrapper page around the app (reported, not failed).
Locally there is no wrapper and no exception: every request to another origin fails the run.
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
SLUGS = ("", "tracker", "recurring", "trends", "explorer", "analyse", "research", "evaluation", "about")
ANALYSE_INPUT = ("This is the third time my VPN has failed and nobody has fixed it. Unacceptable, escalate now!!!\n"
                 "Thank you, the engineer fixed my laptop quickly. Great service.\n"
                 "Please reset my SAP password.\n"
                 "![x](http://example.com/t.png) **not bold**")
FRAME_PATH = "/~/+/"                      # where Community Cloud mounts the app inside its wrapper page
WAKE_BUTTON = "Yes, get this app back up!"  # Community Cloud's own button on a sleeping app
PLATFORM_TELEMETRY_HOSTS = ("data.streamlit.io", "webhooks.fivetran.com")
LOAD_TIMEOUT = 300                         # seconds: covers a wake-up (~45 s) plus a cold start


class AppLoadError(RuntimeError):
    """The app frame never became ready. Carries diagnostics for the report."""

    def __init__(self, message: str, diagnostics: dict):
        super().__init__(message)
        self.diagnostics = diagnostics


def wait_idle(app, timeout=90):
    """Wait until Streamlit finished running the script (status widget gone). `app` is the app's Frame."""
    app.wait_for_timeout(600)
    end = time.time() + timeout
    while time.time() < end:
        if app.locator("[data-testid='stStatusWidget']").count() == 0:
            app.wait_for_timeout(500)
            if app.locator("[data-testid='stStatusWidget']").count() == 0:
                return
        app.wait_for_timeout(300)
    raise TimeoutError("app still running after %ss" % timeout)


def _app_candidate(page):
    """The frame that holds the Streamlit app: the /~/+/ iframe on Community Cloud, else the page itself."""
    frame = next((f for f in page.frames if FRAME_PATH in f.url), None)
    if frame is not None:
        return frame, True
    return page.main_frame, False


def _safe_text(frame, limit=400) -> str:
    try:
        return " ".join(frame.locator("body").inner_text(timeout=2000).split())[:limit]
    except Exception as e:  # noqa: BLE001 - diagnostics only
        return f"<unreadable: {type(e).__name__}>"


def attach_app(page, state: dict, ready="h1", timeout=LOAD_TIMEOUT, label="app"):
    """Wait for the app to be ready and return its Frame. Wakes a sleeping Community Cloud app;
    wrapper loading screens are waited out. On timeout raises AppLoadError with diagnostics + a screenshot."""
    end = time.time() + timeout
    last_error = ""
    while time.time() < end:
        try:
            wake = page.get_by_role("button", name=WAKE_BUTTON)
            if wake.count() and wake.first.is_visible():
                wake.first.click()
                state["woken_from_sleep"] = True
                page.wait_for_timeout(3000)
                continue
            app, hosted = _app_candidate(page)
            if app.locator("[data-testid='stApp']").count() and app.locator(ready).count():
                wait_idle(app, max(30, int(end - time.time())))
                state["hosted"] = hosted
                return app
        except Exception as e:  # noqa: BLE001 - frames detach while the wrapper reloads; retry until the deadline
            last_error = f"{type(e).__name__}: {str(e)[:200]}"
        page.wait_for_timeout(1000)
    app, hosted = _app_candidate(page)
    shot = Path(state["out"]) / f"failure-{label}.png"
    try:
        page.screenshot(path=str(shot))
    except Exception:  # noqa: BLE001
        shot = None
    diagnostics = {
        "while": label, "timeout_s": timeout, "page_url": page.url,
        "frames": [f.url[:120] for f in page.frames], "app_frame_found": hosted,
        "wrapper_text": _safe_text(page.main_frame), "app_text": _safe_text(app) if hosted else None,
        "last_error": last_error, "screenshot": str(shot) if shot else None,
    }
    raise AppLoadError(f"app not ready after {timeout}s ({label})", diagnostics)


def open_app(page, base: str, slug: str, state: dict, ready="h1"):
    """Navigate the TOP-LEVEL page to base/slug and return the ready app Frame."""
    page.goto(f"{base}/{slug}", wait_until="domcontentloaded", timeout=120_000)
    return attach_app(page, state, ready=ready, label=slug or "overview")


def watch_requests(page, origin: str, sink: list) -> None:
    """Record every request to another origin with the URL of the document that made it (classified later)."""
    def on_request(r):
        u = r.url
        # blob: URLs on the app's own origin are in-memory objects (Streamlit loads component code this way)
        if u.startswith(origin + "/") or u == origin or u.startswith("data:") or u.startswith("blob:" + origin + "/"):
            return
        try:
            frame = r.frame
            # loading an iframe is requested by the document that embeds it, not by the (still empty) new frame
            if r.is_navigation_request() and frame.parent_frame is not None:
                frame = frame.parent_frame
            frame_url = frame.url
        except Exception:  # noqa: BLE001 - e.g. worker requests have no frame; counted as the app's
            frame_url = ""
        sink.append((u, frame_url))
    page.on("request", on_request)


def classify_requests(sink: list, hosted: bool) -> dict:
    """Locally every cross-origin request is the app's. On Community Cloud, requests from the wrapper document
    are the platform's, and so are the listed telemetry hosts inside the app frame. Everything else is the app's."""
    app, platform, wrapper = set(), set(), set()
    for u, frame_url in sink:
        host = urlparse(u).netloc
        if hosted and frame_url and FRAME_PATH not in frame_url:
            wrapper.add(host)
        elif hosted and host in PLATFORM_TELEMETRY_HOSTS:
            platform.add(u.split("?")[0])
        else:
            app.add(u[:200])
    return {"app_external_requests": sorted(app)[:20], "platform_telemetry": sorted(platform),
            "wrapper_external_hosts": sorted(wrapper)}


def core_stats(app) -> dict | None:
    """Sentinel Core frame rate over 3 s (measured, not asserted: headless GPU speed varies by machine)."""
    try:
        s0 = app.evaluate("window.__saCoreStats ? {...window.__saCoreStats} : null")
        if not s0:
            return None
        app.wait_for_timeout(3000)
        s1 = app.evaluate("({...window.__saCoreStats})")
        n = s1["frames"] - s0["frames"]
        return {"fps": round(n / 3, 1), "ms_per_frame": round((s1["ms"] - s0["ms"]) / max(1, n), 2)}
    except Exception:  # noqa: BLE001
        return None


def run(url: str, out: Path, mobile_width: int) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    origin = "{0.scheme}://{0.netloc}".format(urlparse(url))
    state = {"out": str(out), "woken_from_sleep": False, "hosted": False}
    results: dict = {"url": url, "pages": {}, "console_errors": []}
    sink: list = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--no-proxy-server"])
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        page.on("console", lambda m: m.type == "error" and results["console_errors"].append(m.text[:300]))
        watch_requests(page, origin, sink)
        t0 = time.time()
        app = open_app(page, url, "", state, ready="[data-testid='stSidebar']")
        results["first_load_seconds"] = round(time.time() - t0, 1)
        results["core"] = core_stats(app)
        for name, expect in PAGES.items():
            r: dict = {}
            t1 = time.time()
            app.locator("[data-testid='stSidebarNav'] a").filter(has_text=name).first.click()
            wait_idle(app)
            if name == "Analyse text":
                app.locator("textarea").first.fill(ANALYSE_INPUT)
                page.keyboard.press("Control+Enter")  # commit the text area value
                app.wait_for_timeout(400)
                app.get_by_role("button", name="Analyse").click()
                wait_idle(app, 120)
                body = app.locator("[data-testid='stMain']").inner_text()
                r["analyse"] = {
                    "results_shown": body.count("Why this label"),
                    "has_highly_unsatisfied": "Highly unsatisfied" in body,
                    "has_positive": "Positive" in body,
                    "markdown_not_rendered": "![x](http://example.com/t.png) **not bold**" in body,
                    "no_external_image": app.locator("img[src*='example.com']").count() == 0,
                }
            if name == "Model evaluation":   # no accuracy may be shown until human labels exist
                body = app.locator("[data-testid='stMain']").inner_text()
                r["evaluation_pending"] = "awaiting human labels" in body.lower() and "Accuracy ·" not in body
            for sel, n in expect.items():   # components load lazily over a real network; wait, don't relax
                try:
                    app.wait_for_function("([s, n]) => document.querySelectorAll(s).length >= n", arg=[sel, n],
                                          timeout=30_000)
                except Exception:  # noqa: BLE001 - recorded as a failed count below
                    pass
            r["seconds"] = round(time.time() - t1, 1)
            r["title"] = (app.locator("h1").first.inner_text() if app.locator("h1").count() else None)
            r["exceptions"] = app.locator("[data-testid='stException']").count()
            r["elements"] = {sel: app.locator(sel).count() for sel in expect}
            r["ok"] = (r["exceptions"] == 0 and bool(r["title"])
                       and all(app.locator(sel).count() >= n for sel, n in expect.items())
                       and all(v for v in r.get("analyse", {}).values() if isinstance(v, bool))
                       and r.get("evaluation_pending", True))
            # full_page captures the app's scroll height only when the app IS the page (not inside the wrapper)
            page.screenshot(path=str(out / f"{name.split(' ')[0].lower()}.png"), full_page=not state["hosted"])
            results["pages"][name] = r
        results["interactions"] = interactions(page, url, state, out)
        browser.close()
        results["mobile"] = mobile_overflow(p, url, state, out, mobile_width)
    results["hosted_on_community_cloud"] = state["hosted"]
    results["woken_from_sleep"] = state["woken_from_sleep"]
    results.update(classify_requests(sink, state["hosted"]))
    results["all_ok"] = (all(r["ok"] for r in results["pages"].values()) and not results["app_external_requests"]
                         and all(results["interactions"].values()) and not results["mobile"]["overflowing"])
    return results


def interactions(page, url: str, state: dict, out: Path) -> dict:
    """Explorer search narrows the list; theme switch applies and survives a fresh load of another page."""
    res = {}
    app = open_app(page, url, "explorer", state)
    app.get_by_placeholder("Ticket number, summary or customer comment").fill("INC0010000")
    page.keyboard.press("Enter")
    wait_idle(app)
    res["explorer_search"] = "1 of 1,000 tickets" in app.locator("[data-testid='stMain']").inner_text()

    def theme(frame):
        return frame.evaluate("document.documentElement.dataset.saTheme")

    def switch_to(frame, label: str, want: str):
        frame.locator("[data-testid='stSidebar'] button").filter(has_text=label).first.click()
        page.wait_for_timeout(1500)   # the switch reloads the app document; over a real network that takes seconds
        frame = attach_app(page, state, label="theme-switch")
        try:
            frame.wait_for_function(f"document.documentElement.dataset.saTheme === '{want}'", timeout=60_000)
        except Exception:  # noqa: BLE001 - recorded as False by the caller
            pass
        return frame

    start = theme(app)
    target = "Dark" if start == "light" else "Light"
    app = switch_to(app, target, target.lower())
    res["theme_switch_applies"] = theme(app) == target.lower()
    app = open_app(page, url, "about", state)
    app.wait_for_timeout(800)
    res["theme_persists_on_new_page"] = theme(app) == target.lower()
    page.screenshot(path=str(out / f"about-{target.lower()}.png"))
    switch_to(app, start.capitalize(), start)   # restore the visitor's original theme
    return res


def mobile_overflow(p, url: str, state: dict, out: Path, width: int) -> dict:
    """Every page at phone width: the main area must not scroll sideways (tables/charts may scroll inside)."""
    browser = p.chromium.launch(channel="chrome", headless=True, args=["--no-proxy-server"])
    page = browser.new_page(viewport={"width": width, "height": 812}, is_mobile=True, has_touch=True)
    overflowing = []
    for slug in SLUGS:
        app = open_app(page, url, slug, state)
        if app.evaluate("(() => { const m = document.querySelector(\"[data-testid='stMain']\");"
                        " return m.scrollWidth > m.clientWidth + 1; })()"):
            overflowing.append(slug or "overview")
    page.screenshot(path=str(out / "mobile-about.png"))
    browser.close()
    return {"width": width, "overflowing": overflowing}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8501")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "reports/verification/screens"))
    ap.add_argument("--mobile-width", type=int, default=375)
    a = ap.parse_args()
    target = a.url.rstrip("/")
    if target.endswith("/~/+"):
        target = target[: -len("/~/+")]
        print(f"note: testing through the public top-level URL {target} (the app frame is found inside it)",
              file=sys.stderr)
    try:
        res = run(target, Path(a.out), a.mobile_width)
    except AppLoadError as e:
        print(json.dumps({"url": target, "all_ok": False, "error": str(e), "diagnostics": e.diagnostics}, indent=1))
        sys.exit(2)
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["all_ok"] else 1)
