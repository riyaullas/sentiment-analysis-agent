"""Smoke-test every page of the Streamlit app in PUBLIC mode (what the hosted site runs)."""
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app" / "streamlit_app.py")
# page file (relative to the app script) -> a word its title must contain
PAGES = {"views/overview.py": "overview", "views/tracker.py": "dissatisfaction", "views/recurring.py": "recurring",
         "views/trends.py": "trends", "views/explorer.py": "explorer", "views/analyse.py": "analyse",
         "views/research.py": "insights", "views/evaluation.py": "evaluation", "views/about.py": "about"}

pytestmark = pytest.mark.skipif(not (ROOT / "app_data" / "demo.db").exists(),
                                reason="app_data/demo.db not built (run export-public)")


@pytest.fixture(autouse=True)
def public_env(monkeypatch, tmp_path):
    monkeypatch.setenv("SA_MODE", "public")
    monkeypatch.setenv("SA_BACKEND", "vader")           # fast; transformer is exercised in the CLI tests
    monkeypatch.setenv("SA_DB_PATH", str(tmp_path / "seeded.db"))  # exercises the seed-on-start path
    import streamlit as st
    st.cache_resource.clear()
    st.cache_data.clear()


@pytest.mark.parametrize("page", PAGES)
def test_page_renders_without_exceptions(page):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception, f"home: {at.exception}"
    at.switch_page(page).run()
    assert not at.exception, f"{page}: {at.exception}"
    assert any(PAGES[page] in t.value.lower() for t in at.title), [t.value for t in at.title]


def test_seed_db_created_and_analyse_works(tmp_path):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert Path(os.environ["SA_DB_PATH"]).exists()
    at.switch_page("views/analyse.py").run()
    at.text_area[0].input("Still broken after 3 calls. Unacceptable, escalate to your manager!!!\nThanks, great help")
    at.button[0].click().run()
    assert not at.exception
    md = " ".join(m.value for m in at.markdown)
    assert "Highly unsatisfied" in md or "Negative" in md
    assert "Positive" in md
    # visitor text is rendered as plain text, not markdown
    shown = [t.value for t in at.text]
    assert "Thanks, great help" in shown


def test_analyse_does_not_render_visitor_markdown():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.switch_page("views/analyse.py").run()
    payload = "![x](http://example.com/t.png) **bold** <b>html</b>"
    at.text_area[0].input(payload)
    at.button[0].click().run()
    assert not at.exception
    assert payload in [t.value for t in at.text]
    assert all("example.com" not in m.value for m in at.markdown)


def test_public_mode_never_exposes_tweet_text():
    import json
    summary = json.loads((ROOT / "app_data" / "twcs_research_summary.json").read_text())
    blob = json.dumps(summary)
    for forbidden in ('"text"', "text_masked", "tweet_id", "author_id"):
        assert forbidden not in blob
