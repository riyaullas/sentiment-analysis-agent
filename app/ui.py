"""Design system for the web app: palette, human-readable labels and the shared chart style.

Presentation only. Nothing here changes data or analysis results; it only decides how they are shown.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

SENTIMENT_ORDER = ["positive", "neutral", "negative", "highly_unsatisfied"]
LABEL_NAMES = {"positive": "Positive", "neutral": "Neutral", "negative": "Negative",
               "highly_unsatisfied": "Highly unsatisfied"}
SENTIMENT_LABEL_ORDER = [LABEL_NAMES[s] for s in SENTIMENT_ORDER]

# Sentiment colours are reserved for sentiment. Every value has at least 4.5:1 contrast on the theme background.
_PALETTE = {
    "light": {
        "sentiment": {"positive": "#15803D", "neutral": "#64748B", "negative": "#B45309",
                      "highly_unsatisfied": "#BE123C"},
        "accent": "#4F46E5",
        "sequential": ["#EEF2FF", "#C7D2FE", "#818CF8", "#4F46E5", "#312E81"],
    },
    "dark": {
        "sentiment": {"positive": "#4ADE80", "neutral": "#94A3B8", "negative": "#FBBF24",
                      "highly_unsatisfied": "#FB7185"},
        "accent": "#818CF8",
        "sequential": ["#1E1B4B", "#3730A3", "#4F46E5", "#818CF8", "#C7D2FE"],
    },
}

SIGNAL_NAMES = {
    "strong_negative": "Strong negativity", "escalation": "Escalation language",
    "repeated_contact": "Repeated contact", "profanity": "Profanity",
    "exclamations": "Repeated exclamation marks", "urgency": "Urgency", "shouting": "Shouting (capitals)",
}

COLUMN_NAMES = {
    "number": "Ticket", "opened_at": "Opened", "priority": "Priority", "state": "State", "category": "Category",
    "assignment_group": "Assignment group", "sentiment": "Sentiment", "signals": "Signal count",
    "reasons": "Signals", "customer_comment": "Customer comment", "short_description": "Summary",
    "confidence": "Model confidence", "cluster": "Group", "top_terms": "Top terms", "tickets": "Tickets",
    "main_category": "Main category", "dissatisfied_share": "Dissatisfied", "highly_unsatisfied": "Highly unsatisfied",
    "reopened": "Reopened", "peak_week": "Peak week", "peak_week_tickets": "Tickets in peak week",
    "example": "Example ticket", "week": "Week", "total": "Tickets", "dissatisfied": "Dissatisfied tickets",
    "robust_z": "Robust z-score",
}

CHART_CONFIG = {"displayModeBar": False, "displaylogo": False}


def theme_type() -> str:
    """'light' or 'dark', as reported by the browser session (light if unknown)."""
    try:
        kind = st.context.theme.type
    except Exception:  # noqa: BLE001 - not available outside a browser session (e.g. AppTest)
        kind = None
    return kind if kind in _PALETTE else "light"


def palette() -> dict:
    return _PALETTE[theme_type()]


def pretty(cat: str) -> str:
    return LABEL_NAMES.get(cat, cat)


def sentiment_colors() -> dict:
    """Colour map keyed by display label (e.g. 'Highly unsatisfied')."""
    return {LABEL_NAMES[k]: v for k, v in palette()["sentiment"].items()}


def signals_text(reasons) -> str:
    """'strong_negative,escalation' or ['escalation'] -> 'Strong negativity, Escalation language'."""
    if reasons is None or (isinstance(reasons, float) and pd.isna(reasons)):
        return ""
    items = reasons.split(",") if isinstance(reasons, str) else list(reasons)
    return ", ".join(SIGNAL_NAMES.get(r.strip(), r.strip()) for r in items if r and r.strip())


def for_display(df: pd.DataFrame) -> pd.DataFrame:
    """A copy with readable values and column headers, for tables only."""
    out = df.copy()
    for col in ("sentiment", "model_label"):
        if col in out:
            out[col] = out[col].map(lambda v: pretty(v) if isinstance(v, str) else v)
    if "reasons" in out:
        out["reasons"] = out["reasons"].map(signals_text)
    return out.rename(columns=COLUMN_NAMES)


def style(fig, *, x: str | None = None, y: str | None = None, legend: bool = True, height: int | None = None):
    """Apply the shared chart style. Axis titles are given in plain words, or hidden when None."""
    fig.update_layout(
        xaxis_title=x, yaxis_title=y, showlegend=legend, legend_title_text="",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        margin=dict(l=8, r=8, t=40 if legend else 16, b=8),
        hoverlabel=dict(font_size=13),
        bargap=0.25,
    )
    if height:
        fig.update_layout(height=height)
    fig.update_xaxes(automargin=True, tickangle=0)
    fig.update_yaxes(automargin=True)
    return fig


# ---------------------------------------------------------------- components (phase 2)
BADGE_COLORS = {"positive": "green", "neutral": "gray", "negative": "orange", "highly_unsatisfied": "red"}
DATA_SOURCES = {
    "synthetic": (":violet-badge[:material/science: Synthetic demo data]",
                  "1,000 synthetic ServiceNow-style tickets generated for this proof of concept. Sentiment is the "
                  "model's prediction; it is never used to claim real-world accuracy."),
    "real": (":blue-badge[:material/public: Real data · TWCS 2017]",
             "Customer Support on Twitter (Kaggle, CC BY-NC-SA 4.0). Aggregates only: no tweet text, IDs or "
             "authors are published."),
}
PREDICTION_BADGE = ":orange-badge[:material/psychology: Model predictions, not human labels]"


def page_header(title: str, subtitle: str, source: str | None = None, badges: tuple[str, ...] = ()) -> None:
    """Title, data-source chip(s) and a one-line subtitle. Replaces the large banner repeated on every page."""
    st.title(title)
    chips = ([DATA_SOURCES[source][0]] if source else []) + list(badges)
    if chips:
        st.markdown(" ".join(chips))
    note = DATA_SOURCES[source][1] if source else ""
    st.caption(f"{subtitle}  \n{note}" if note else subtitle)


def sentiment_badge(cat: str) -> str:
    """Markdown for a coloured sentiment pill."""
    return f":{BADGE_COLORS.get(cat, 'gray')}-badge[{pretty(cat)}]"


def signal_names(reasons) -> list[str]:
    text = signals_text(reasons)
    return [s for s in text.split(", ") if s]


def signal_chips(reasons) -> str:
    """Markdown for grey signal chips, or an em dash when no signal fired."""
    names = signal_names(reasons)
    return " ".join(f":gray-badge[{n}]" for n in names) if names else "—"


def kpi_row(cards: list[dict]) -> None:
    """KPI cards that wrap onto extra rows on narrow screens.

    Each card: label, value, and optionally context (grey line under the value), help, trend (list of numbers
    for a sparkline) and chart ('line' | 'bar' | 'area').
    """
    with st.container(horizontal=True, gap="small"):
        for c in cards:
            st.metric(c["label"], c["value"], delta=c.get("context"), delta_color="off", delta_arrow="off",
                      help=c.get("help"), border=True, width=c.get("width", "stretch"),
                      chart_data=c.get("trend"), chart_type=c.get("chart", "line"))


def empty_state(title: str, body: str, steps: list[tuple[bool, str]] | None = None,
                icon: str = ":material/hourglass_top:") -> None:
    """A designed 'nothing here yet' card with an optional progress checklist."""
    with st.container(border=True):
        st.markdown(f"#### {icon} {title}")
        st.markdown(body)
        for done, text in steps or []:
            mark = ":green[:material/check_circle:]" if done else ":gray[:material/radio_button_unchecked:]"
            st.markdown(f"{mark} {text}")


def section(title: str, caption: str | None = None) -> None:
    st.subheader(title)
    if caption:
        st.caption(caption)


def chart(fig, container=None) -> None:
    """Render a chart. Its title is shown as app text above the plot, so a legend never collides with it."""
    target = container or st
    title = fig.layout.title.text
    if title:
        target.markdown(f"**{title}**")
        fig.update_layout(title_text=None)
    target.plotly_chart(fig, width="stretch", config=CHART_CONFIG)
