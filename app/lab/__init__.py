"""Intelligence Lab design layer (Phase 4 prototype): palette, Plotly styling, components.

Presentation only. All numbers come from the existing analytics functions and app_data/.
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"

SENTIMENT_ORDER = ["positive", "neutral", "negative", "highly_unsatisfied"]
LABELS = {"positive": "Positive", "neutral": "Neutral", "negative": "Negative", "highly_unsatisfied": "Highly unsatisfied"}

# "Orange means attention": the signal colour marks what needs a human. Lightness differs per sentiment, so the
# ramp survives colour-blindness and greyscale. Marks >= 3:1, text colours >= 4.5:1 on the canvas (tests/test_lab.py).
PALETTE = {
    "light": {"canvas": "#F3F1EC", "panel": "#FBFAF7", "ink": "#141414", "ink2": "#4A4844", "ink3": "#6B6862",
              "grid": "#D6D2C9", "signal": "#F04A0C", "signal_ink": "#C2410C",
              "sentiment": {"positive": "#2F6F55", "neutral": "#85827B", "negative": "#3A3733",
                            "highly_unsatisfied": "#F04A0C"},
              "core": {"facet": "#F7F5F0", "facetDark": "#BDB8AE", "edge": "#141414"}},
    "dark": {"canvas": "#111110", "panel": "#1A1918", "ink": "#F1EEE6", "ink2": "#C9C5BB", "ink3": "#A29E95",
             "grid": "#2A2826", "signal": "#FF6A2B", "signal_ink": "#FF6A2B",
             "sentiment": {"positive": "#5FBF94", "neutral": "#8E8B84", "negative": "#E9E4D9",
                           "highly_unsatisfied": "#FF6A2B"},
             "core": {"facet": "#2A2826", "facetDark": "#4A4743", "edge": "#F1EEE6"}},
}
MONO = 'ui-monospace, "Cascadia Mono", "SF Mono", "Segoe UI Mono", Consolas, monospace'


def theme() -> str:
    try:
        kind = st.context.theme.type
    except Exception:  # noqa: BLE001 - no browser session (AppTest)
        kind = None
    return kind if kind in PALETTE else "light"


def pal() -> dict:
    return PALETTE[theme()]


def inject() -> None:
    """Lab stylesheet for the page that calls it (prototype: Overview only)."""
    st.markdown(f"<style>{(ASSETS / 'lab.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
