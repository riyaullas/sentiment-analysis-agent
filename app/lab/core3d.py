"""Sentinel Core: the lab's 3D object (raw WebGL via st.components.v2, ~12 KB inline JS, no library)."""
from __future__ import annotations

import streamlit as st

from . import HERE, LABELS, SENTIMENT_ORDER, pal

_JS = (HERE / "core3d.js").read_text(encoding="utf-8")
_CSS = ":host { display:block; }"
_component = st.components.v2.component("sa_sentinel_core", js=_JS, css=_CSS)


def sentinel_core(shares: dict[str, float], *, state: str = "idle", height: int = 380, key: str = "core"):
    """Mount the core. `shares` are the real sentiment shares (0..1) and set the ring's arc lengths."""
    p = pal()
    colors = {**p["sentiment"], **p["core"], "signal": p["signal"]}
    values = [float(shares.get(k, 0.0)) for k in SENTIMENT_ORDER]
    label = "Sentinel Core. Ring arcs show the sentiment mix: " + ", ".join(
        f"{LABELS[k]} {v:.0%}" for k, v in zip(SENTIMENT_ORDER, values)) + "."
    return _component(data={"shares": values, "colors": colors, "state": state, "height": height, "label": label},
                      key=key, height=height, width="stretch")
