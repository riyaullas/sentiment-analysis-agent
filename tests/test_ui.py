"""Design-system regression tests: tokens, theme switching contract, contrast and safe rendering."""
import re
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import ui  # noqa: E402

CSS = (ROOT / "app" / "assets" / "theme.css").read_text(encoding="utf-8")


def _block(selector: str) -> str:
    m = re.search(re.escape(selector) + r"\s*\{(.*?)\n\}", CSS, re.S)
    assert m, selector
    return m.group(1)


def test_every_colour_token_is_defined_for_both_themes():
    light = set(re.findall(r"(--sa-[a-z0-9-]+):", _block(":root")))
    dark = set(re.findall(r"(--sa-[a-z0-9-]+):", _block('html[data-sa-theme="dark"]')))
    colour_tokens = {t for t in light if not t.startswith(("--sa-radius", "--sa-space", "--sa-font", "--sa-tracking"))}
    assert colour_tokens <= dark, sorted(colour_tokens - dark)


def test_pages_add_no_css_of_their_own():
    for page in (ROOT / "app" / "views").glob("*.py"):
        text = page.read_text(encoding="utf-8")
        assert "<style" not in text and "unsafe_allow_html" not in text, page.name


def test_theme_storage_key_matches_bundled_streamlit_frontend():
    """The in-app switcher writes Streamlit's own stored theme. Fail loudly if an upgrade changes the key."""
    import streamlit
    js_dir = Path(streamlit.__file__).parent / "static" / "static" / "js"
    bundle = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in js_dir.glob("*.js")
                     if "CACHED_THEME_VERSION" in p.read_text(encoding="utf-8", errors="ignore"))
    assert "stActiveTheme-${window.location.pathname}" in bundle
    assert re.search(r"var \w+=2,\w+=`stActiveTheme-\$\{window\.location\.pathname\}`", bundle)
    assert ui.THEME_STORAGE_KEY.endswith("-v2")
    for choice in ("Light", "Dark", "System"):
        assert f'`{choice}`' in bundle  # the values Streamlit accepts


def _contrast(a: str, b: str) -> float:
    def lum(h):
        r = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        f = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in r]
        return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]
    x, y = lum(a), lum(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


@pytest.mark.parametrize("theme,surfaces", [("light", ("#FBFAF7", "#F3F1EC")), ("dark", ("#1A1918", "#111110"))])
def test_sentiment_marks_and_accent_meet_contrast(theme, surfaces):
    """Lab palette: sentiment colours are chart MARKS (>= 3:1, WCAG 1.4.11); the chart accent is ink (>= 4.5:1)."""
    pal = ui._PALETTE[theme]
    for surface in surfaces:
        for name, colour in pal["sentiment"].items():
            assert _contrast(colour, surface) >= 3.0, (theme, name, colour)
        assert _contrast(pal["accent"], surface) >= 4.5, (theme, "accent")


def test_badge_text_colours_meet_contrast():
    """Badge slots are remapped to the Lab palette in config.toml; their TEXT must reach 4.5:1 on the panel."""
    import tomllib
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
    for theme, panel in (("light", "#FBFAF7"), ("dark", "#1A1918")):
        for slot in ("green", "gray", "blue", "red", "violet", "orange", "yellow"):
            colour = cfg[theme][f"{slot}TextColor"]
            assert _contrast(colour, panel) >= 4.5, (theme, slot, colour)


def test_no_indigo_or_violet_left():
    import colorsys
    import tomllib
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
    colours = [v for t in ("light", "dark") for k, v in cfg[t].items() if isinstance(v, str) and v.startswith("#")]
    colours += re.findall(r"#[0-9A-Fa-f]{6}", CSS + (ROOT / "app" / "assets" / "lab.css").read_text(encoding="utf-8"))
    for f in ("logo.svg", "mark.svg"):
        colours += re.findall(r"#[0-9A-Fa-f]{6}", (ROOT / "app" / "assets" / f).read_text(encoding="utf-8"))
    for c in colours:
        r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
        h, l_, sat = colorsys.rgb_to_hls(r, g, b)
        assert not (sat > 0.25 and 0.5 <= h <= 0.97), c          # blue, indigo, violet, pink


def test_sentiment_colours_are_consistent_between_python_and_css():
    for theme, block in (("light", ":root"), ("dark", 'html[data-sa-theme="dark"]')):
        css = _block(block)
        for key, token in (("positive", "positive"), ("neutral", "neutral"), ("negative", "negative"),
                           ("highly_unsatisfied", "highly")):
            assert f"--sa-{token}: {ui._PALETTE[theme]['sentiment'][key]};" in css, (theme, key)


def test_html_components_escape_their_input(monkeypatch):
    captured = []
    monkeypatch.setattr(ui.st, "html", lambda body, **kw: captured.append(body))
    ui.detail_list([("Comment", "<script>alert(1)</script>")])
    ui.quote("<img src=x onerror=alert(1)>")
    joined = "".join(captured)
    assert "<script>alert" not in joined and "<img" not in joined
    assert "&lt;script&gt;" in joined


def test_labels_are_human_readable():
    df = pd.DataFrame({"sentiment": ["highly_unsatisfied"], "reasons": ["strong_negative,repeated_contact"],
                       "opened_at": [pd.Timestamp("2026-06-01")]})
    out = ui.for_display(df)
    assert list(out.columns) == ["Sentiment", "Signals", "Opened"]
    assert out.iloc[0]["Sentiment"] == "Highly unsatisfied"
    assert out.iloc[0]["Signals"] == "Strong negativity, Repeated contact"
    assert set(ui.SIGNAL_HELP) == set(ui.SIGNAL_NAMES.values())


def test_theme_switch_script_targets_every_page_and_valid_values():
    for choice in ("Light", "Dark", "System"):
        js = ui._apply_theme_js(choice)
        assert f'var v = "{choice}"' in js
        assert "-v2'" in js and "localStorage.setItem" in js and "location.reload()" in js
        for slug in [p for p in ui.PAGE_PATHS if p]:
            assert f'"{slug}"' in js


def test_page_paths_match_navigation_files():
    views = {p.stem for p in (ROOT / "app" / "views").glob("*.py")}
    assert {p for p in ui.PAGE_PATHS if p} == views - {"overview"}


def test_accessibility_and_responsive_rules_are_present():
    assert ":focus-visible" in CSS                       # visible keyboard focus
    assert "prefers-reduced-motion" in CSS               # motion can be turned off
    assert "container-type: inline-size" in CSS          # KPI grid adapts to the content width (sidebar-aware)
    for n in (1, 2, 3, 5):
        assert f'st-key-sa-kpirow{n}-' in CSS
    assert "@media (max-width: 640px)" in CSS and "@media (max-width: 1000px)" in CSS
    # long labels wrap rather than being cut off
    assert 'text-overflow: clip !important' in CSS


def test_public_pages_never_read_raw_or_annotation_data():
    forbidden = ("data/raw", "data/annotations", "data/processed", "data/db", "twcs_messages", "text_masked",
                 "KEY_do_not_share", "_TO_ANNOTATE", "FROM annotations")
    for page in list((ROOT / "app" / "views").glob("*.py")) + [ROOT / "app" / "common.py"]:
        text = page.read_text(encoding="utf-8")
        for f in forbidden:
            assert f not in text, (page.name, f)


def test_no_third_party_assets():
    """Material-icon favicons and web fonts would make visitors' browsers call Google (fonts.gstatic.com)."""
    shell = (ROOT / "app" / "streamlit_app.py").read_text(encoding="utf-8")
    assert 'page_icon=":material' not in shell and (ROOT / "app" / "assets" / "favicon.png").exists()
    for f in [ROOT / "app" / "assets" / "theme.css", ROOT / ".streamlit" / "config.toml",
              *(ROOT / "app" / "views").glob("*.py"), ROOT / "app" / "ui.py"]:
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"https?://(fonts\.|cdn|unpkg|googleapis|gstatic)", text), f.name


def test_selected_customdata_handles_list_and_mapping_events():
    assert ui.selected_customdata(None) is None
    assert ui.selected_customdata({"selection": {"points": []}}) is None
    assert ui.selected_customdata({"selection": {"points": [{"customdata": [6, 98]}]}}) == [6, 98]
    # Streamlit can deliver customdata built from a NumPy array as an index-keyed mapping (caused a KeyError)
    assert ui.selected_customdata({"selection": {"points": [{"customdata": {"1": 98, "0": 6}}]}}) == [6, 98]
    assert ui.selected_customdata({"selection": {"points": [{"customdata": "negative"}]}}) == ["negative"]
