"""Sentiment Analysis Agent — Streamlit web application (entry point and navigation).

Run locally:   streamlit run app/streamlit_app.py
Production:    see docs/DEPLOYMENT.md (Docker on Render, custom domain, HTTPS)

Each page lives in app/views/. Shared data access is in app/common.py; the design system in app/ui.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "src", ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import streamlit as st  # noqa: E402

from sentiment_agent import __version__  # noqa: E402
from sentiment_agent.logging_utils import setup_logging  # noqa: E402

# Local favicon: a :material/...: page icon is fetched from fonts.gstatic.com, a third-party request.
st.set_page_config(page_title="Sentiment Analysis Agent",
                   page_icon=str(Path(__file__).resolve().parent / "assets" / "favicon.png"), layout="wide",
                   menu_items={"About": f"Sentiment Analysis Agent v{__version__}"})
setup_logging()

import ui  # noqa: E402
from common import runtime, warm_up_grouping  # noqa: E402  (imported after set_page_config)

ui.inject_theme()

PAGES = {
    "Monitor": [
        st.Page("views/overview.py", title="Overview", icon=":material/space_dashboard:", default=True),
        st.Page("views/tracker.py", title="Dissatisfaction tracker", icon=":material/sentiment_dissatisfied:"),
        st.Page("views/recurring.py", title="Recurring issues", icon=":material/hub:"),
        st.Page("views/trends.py", title="Trends & anomalies", icon=":material/monitoring:"),
    ],
    "Investigate": [
        st.Page("views/explorer.py", title="Ticket explorer", icon=":material/table_view:"),
        st.Page("views/analyse.py", title="Analyse text", icon=":material/edit_note:"),
    ],
    "Research": [
        st.Page("views/research.py", title="Real-data insights", icon=":material/public:"),
        st.Page("views/evaluation.py", title="Model evaluation", icon=":material/fact_check:"),
    ],
    "More": [
        st.Page("views/about.py", title="About", icon=":material/info:"),
    ],
}


ASSETS = ROOT / "app" / "assets"


SECTION_OF = {page.title: section for section, pages in PAGES.items() for page in pages}


def sidebar_footer() -> None:
    """Theme switcher and product facts, pinned under the navigation."""
    with st.sidebar.container(key="sa-sidebar-footer"):
        ui.theme_switcher()
        try:
            live = "RoBERTa (pretrained)" if runtime().backend == "transformer" else "VADER lexicon baseline"
        except FileNotFoundError:
            live = "unavailable"
        st.html(f'<div class="sa-side-meta"><b>Live analysis:</b> {ui.esc(live)}<br>'
                f'<b>Stored predictions:</b> RoBERTa (pretrained)<br>'
                f'<b>Data:</b> synthetic demo tickets · TWCS aggregates<br>'
                f'ITSM sentiment analytics · v{ui.esc(__version__)}</div>')


def main() -> None:
    st.logo(str(ASSETS / "logo.svg"), icon_image=str(ASSETS / "mark.svg"), size="medium")
    nav = st.navigation(PAGES)
    sidebar_footer()
    ui.CURRENT_SECTION = SECTION_OF.get(nav.title)
    try:
        nav.run()
    except FileNotFoundError as exc:
        st.error(f"Data not available: {exc}")
    warm_up_grouping()   # after the page has rendered, so it never delays the page being viewed


main()
