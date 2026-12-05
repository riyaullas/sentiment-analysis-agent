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
    # lab pages render their heading as HTML (st.html) instead of st.title
    headings = [t.value.lower() for t in at.title] + [str(h.proto.body).lower() for h in at.get("html")]
    assert any(PAGES[page] in h for h in headings), [t.value for t in at.title]


def test_seed_db_created_and_analyse_works(tmp_path):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert Path(os.environ["SA_DB_PATH"]).exists()
    at.switch_page("views/analyse.py").run()
    at.text_area[0].input("Still broken after 3 calls. Unacceptable, escalate to your manager!!!\nThanks, great help")
    next(b for b in at.button if b.label == "Analyse").click().run()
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
    next(b for b in at.button if b.label == "Analyse").click().run()
    assert not at.exception
    assert payload in [t.value for t in at.text]
    assert all("example.com" not in m.value for m in at.markdown)


def test_public_mode_never_exposes_tweet_text():
    import json
    summary = json.loads((ROOT / "app_data" / "twcs_research_summary.json").read_text())
    blob = json.dumps(summary)
    for forbidden in ('"text"', "text_masked", "tweet_id", "author_id"):
        assert forbidden not in blob


def test_analyse_examples_fill_input_and_results_explain_the_label():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.switch_page("views/analyse.py").run()
    next(b for b in at.button if b.label == "All four").click().run()
    assert at.text_area(key="analyse_text").value.count("\n") == 3
    next(b for b in at.button if b.label == "Analyse").click().run()
    assert not at.exception
    assert sum(c.value == "Why this label" for c in at.caption) == 4
    assert any("Analysed with" in c.value and "dissatisfaction-rules" in c.value for c in at.caption)


def test_explorer_search_filters_and_clear_resets():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.switch_page("views/explorer.py").run()
    at.text_input(key="ex_q").input("INC0010000").run()
    assert not at.exception
    assert any(m.value.startswith("**1** of 1,000 tickets") for m in at.markdown)
    next(b for b in at.button if b.label == "Clear filters").click().run()
    assert at.text_input(key="ex_q").value == ""
    assert any(m.value.startswith("**1,000** of 1,000 tickets") for m in at.markdown)


def test_explorer_and_tracker_sort_by_itsm_priority():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.switch_page("views/explorer.py").run()
    box = at.selectbox(key="ex_sort")
    assert box.value == "Newest first"                      # unchanged default
    first = at.dataframe[0].value
    assert first["Opened"].is_monotonic_decreasing
    box.select("ITSM priority (P1 first)").run()
    assert not at.exception
    prio = at.dataframe[0].value["ITSM priority"].str[0].astype(int)
    assert prio.is_monotonic_increasing and prio.iat[0] == 1

    at.switch_page("views/tracker.py").run()
    assert not at.exception
    assert next(s for s in at.selectbox if s.label == "Sort by").value == "Follow-up order"


def test_evaluation_page_shows_metrics_only_when_a_report_exists(tmp_path, monkeypatch):
    """Renders the results layout from an ARTIFICIAL report in a temp folder (never shipped, never real data)."""
    import json
    import shutil

    import pandas as pd
    from streamlit.testing.v1 import AppTest

    import sentiment_agent.runtime as runtime_mod
    from sentiment_agent.evaluation.evaluate import evaluate_frame

    at = AppTest.from_file(APP, default_timeout=120).run()
    at.switch_page("views/evaluation.py").run()
    assert not at.exception
    assert not any("Accuracy" in m.label for m in at.metric)          # pending: no accuracy shown

    ids = [f"t{i}" for i in range(8)]
    gold = pd.DataFrame({"item_id": ids, "gold": ["positive", "neutral", "negative", "highly_unsatisfied"] * 2})
    key = pd.DataFrame({"item_id": ids, "sample_type": ["random"] * 4 + ["enriched"] * 4,
                        "category": ["positive", "neutral", "negative", "negative"] * 2,
                        "model_label": ["positive", "neutral", "negative", "negative"] * 2})
    report = {"generated_at": "TEST", "agreement": {"annotators": ["T1", "T2"], "gold_items": 8, "kappa_4cat": 0.5},
              "results": evaluate_frame(gold, key)}
    app_data = tmp_path / "app_data"
    app_data.mkdir()
    shutil.copy(ROOT / "app_data" / "demo.db", app_data / "demo.db")
    shutil.copy(ROOT / "app_data" / "twcs_research_summary.json", app_data / "twcs_research_summary.json")
    (app_data / "evaluation_latest.json").write_text(json.dumps(report, default=list))
    monkeypatch.setattr(runtime_mod, "APP_DATA", app_data)
    import streamlit as st
    st.cache_resource.clear()

    at = AppTest.from_file(APP, default_timeout=120).run()
    at.switch_page("views/evaluation.py").run()
    assert not at.exception, at.exception
    labels = [m.label for m in at.metric]
    assert "Accuracy · 4 categories" in labels and "Accuracy · 3 classes" in labels
    assert "Agreement κ (4 categories)" in labels
    assert not any("Where the annotators disagree" in h.value for h in at.subheader)

    # annotator agreement detail appears only when the (artificial) report carries it
    from sentiment_agent.evaluation.annotation import LABEL_SET
    from sentiment_agent.evaluation.metrics import annotator_agreement
    report["agreement"]["annotator_agreement"] = {"rows": "T1", "columns": "T2", **annotator_agreement(
        ["positive", "negative", "highly_unsatisfied"], ["positive", "highly_unsatisfied", "negative"], LABEL_SET)}
    (app_data / "evaluation_latest.json").write_text(json.dumps(report, default=list))
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.switch_page("views/evaluation.py").run()
    assert not at.exception, at.exception
    page_text = " ".join([str(h.proto.body) for h in at.get("html")] + [h.value for h in at.subheader])
    assert "Where the annotators disagree" in page_text and "Agreement per category" in page_text


def test_evaluation_page_shows_annotation_progress_but_no_metrics_while_pending(tmp_path, monkeypatch):
    """ARTIFICIAL progress file (counts only): progress is shown, agreement says Pending, no accuracy appears."""
    import json
    import shutil

    from streamlit.testing.v1 import AppTest

    import sentiment_agent.runtime as runtime_mod

    app_data = tmp_path / "app_data"
    app_data.mkdir()
    for name in ("demo.db", "twcs_research_summary.json"):
        shutil.copy(ROOT / "app_data" / name, app_data / name)
    status = {"generated_at": "TEST", "stage": "annotation_in_progress",
              "composition": {"items": 500, "random": 300, "enriched": 200, "pilot": 50, "pilot_random": 32,
                              "pilot_enriched": 18},
              "annotators": {a: {"labelled": n, "expected": 500, "pilot_labelled": min(n, 50), "pilot_expected": 50,
                                 "main_labelled": max(0, n - 50), "main_expected": 450, "state": "in_progress"}
                             for a, n in (("A1", 120), ("A2", 37))}}
    (app_data / "annotation_status.json").write_text(json.dumps(status))
    monkeypatch.setattr(runtime_mod, "APP_DATA", app_data)
    import streamlit as st
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.switch_page("views/evaluation.py").run()
    assert not at.exception, at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics.get("Annotator A1") == "120 / 500" and metrics.get("Annotator A2") == "37 / 500"
    assert metrics.get("Annotator agreement") == "Pending" and metrics.get("Evaluation set") == "450"
    assert not any("Accuracy" in label or "Macro" in label for label in metrics)


def test_analyse_page_states_which_model_runs():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.switch_page("views/analyse.py").run()
    assert not at.exception
    import html as _html
    captions = _html.unescape(" ".join([c.value for c in at.caption] + [str(h.proto.body) for h in at.get("html")]))
    if os.environ.get("SA_BACKEND") == "vader":
        assert "same model and rules" not in captions
        assert "dashboard's stored predictions come from RoBERTa" in captions
        assert "agreement between two models, not accuracy" in captions
        assert "demo ticket comments" in captions and "real customer tweets" in captions


def test_trends_period_without_customer_comments_shows_empty_state():
    """Regression (Phase 5): a period whose tickets all lack a customer comment has no share to chart; it must show
    an explanation instead of crashing (idxmax on an all-NaN share)."""
    from datetime import date

    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.switch_page("views/trends.py").run()
    assert not at.exception
    at.session_state["trend_period"] = (date(2026, 8, 1), date(2026, 8, 1))   # 1 ticket, no comment, in demo.db
    at.run()
    assert not at.exception, at.exception
    assert any("No customer comments in this period" in m.value for m in at.markdown)


def test_analyse_flags_needs_review_without_changing_the_label():
    """Audit S1: VADER rates this positive. The page keeps the label and flags the disagreement for review."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.switch_page("views/analyse.py").run()
    at.text_area[0].input("This is my third complaint. Resolve ASAP.")
    next(b for b in at.button if b.label == "Analyse").click().run()
    assert not at.exception
    md = " ".join(m.value for m in at.markdown)
    assert ":green-badge[Positive]" in md and "Needs review" in md
    assert "Highly unsatisfied" not in md.replace("Highly unsatisfied]", "")  # no forced escalation
