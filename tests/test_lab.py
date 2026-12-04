"""Intelligence Lab prototype: palette contrast, honest data binding, no third-party assets, safe fallbacks."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import lab  # noqa: E402

JS = (ROOT / "app" / "lab" / "core3d.js").read_text(encoding="utf-8")
CSS = (ROOT / "app" / "assets" / "lab.css").read_text(encoding="utf-8")


def _contrast(a, b):
    def lum(h):
        r = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        f = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in r]
        return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]
    x, y = lum(a), lum(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_palette_contrast(theme):
    p = lab.PALETTE[theme]
    for bg in (p["canvas"], p["panel"]):
        for name in ("ink", "ink2", "ink3", "signal_ink"):
            assert _contrast(p[name], bg) >= 4.5, (theme, name)
        for s, colour in p["sentiment"].items():
            assert _contrast(colour, bg) >= 3.0, (theme, s)    # graphical marks (WCAG 1.4.11)


def test_no_blue_violet_pink_in_lab_palette():
    import colorsys
    for theme in lab.PALETTE.values():
        for colour in [theme["signal"], *theme["sentiment"].values()]:
            r, g, b = (int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))
            h, l_, s = colorsys.rgb_to_hls(r, g, b)
            assert not (s > 0.25 and 0.5 <= h <= 0.97), colour      # 180-350 degrees: blue, violet, pink


def test_core_is_dependency_free_and_safe():
    assert len(JS.encode()) < 20_000                                    # no bundled 3D library
    assert not re.search(r"https?://", JS) and "import " not in JS      # nothing fetched, nothing imported
    assert "prefers-reduced-motion" in JS and "svgFallback" in JS       # reduced motion + no-WebGL fallback
    assert "IntersectionObserver" in JS and "visibilitychange" in JS    # paused when off-screen / hidden
    assert "isConnected" in JS                                          # stops when Streamlit unmounts it


def test_lab_css_has_reduced_motion_and_no_external_urls():
    assert "@media (prefers-reduced-motion: reduce)" in CSS
    assert not re.search(r"url\(|https?://|@import", CSS)


def test_streamlit_components_v2_available():
    import streamlit as st
    assert callable(getattr(st.components.v2, "component", None))


def test_overview_prototype_renders_with_real_numbers():
    from streamlit.testing.v1 import AppTest
    import os
    os.environ.setdefault("SA_BACKEND", "vader")
    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=120).run()
    assert not at.exception
    html = " ".join(str(h.proto.body) for h in at.get("html"))
    assert "1,000" in html and "Signal<br>command" in html
    from sentiment_agent.analytics import queries as Q
    from sentiment_agent.db.database import Database
    df = Q.load_ticket_sentiment(Database(ROOT / "app_data" / "demo.db"))
    assert f"{Q.kpis(df)['open_highly_unsatisfied']:,}</div>" in html
