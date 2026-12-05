"""Public export boundary: only whitelisted aggregates leave the machine (artificial data only)."""
import json
import re

import pandas as pd
import pytest

from sentiment_agent.db.database import Database
from sentiment_agent.pipeline.export_public import MIN_CELL_N, export_public, public_evaluation
from sentiment_agent.pipeline.ingest import ingest_tickets
from sentiment_agent.pipeline.score import score
from sentiment_agent.sentiment.engine import SentimentEngine
from sentiment_agent.tickets.generator import generate_to_csv

SECRET_TEXT = "my order 12345 never arrived @SomeBrand"


@pytest.fixture
def pipeline(tmp_settings, fake_backend):
    """Tiny local pipeline: 200 demo tickets + 130 artificial TWCS messages (one day has only 5 messages)."""
    generate_to_csv(tmp_settings)
    ingest_tickets(tmp_settings)
    db = Database(tmp_settings.path("database"))
    days = ["2017-10-02T10:00:00Z"] * 5 + ["2017-10-03T11:00:00Z"] * 125
    msgs = pd.DataFrame({"tweet_id": range(900000000000000000, 900000000000000130), "created_at": days,
                         "brand": ["BrandA"] * 80 + ["BrandB"] * 50, "conversation_id": range(130), "depth": 0,
                         "has_company_reply": 1, "text_masked": SECRET_TEXT, "sample_name": "t"})
    db.upsert_frame("twcs_messages", msgs, key="tweet_id")
    eng = SentimentEngine(tmp_settings, backend=fake_backend)
    score(tmp_settings, target="all", engine=eng)
    return tmp_settings


def _report(status="complete"):
    return {"generated_at": "T", "status": status, "dataset": "TWCS", "batch": "twcs_batch_X",
            "predictions": {"run_id": 4, "model_name": "m", "rule_version": "v1.1"},
            "coverage": {"priya": {"labelled": 450, "expected": 450, "share": 1.0, "missing": 0},
                         "rahul": {"labelled": 450, "expected": 450, "share": 1.0, "missing": 0}},
            "pilot": {"items": 50, "source": "first 50 rows of twcs_batch_X_TO_ANNOTATE.csv", "kappa_4cat": .4},
            "agreement": {"annotators": ["priya", "rahul"], "kappa_4cat": .7, "gold_items": 400,
                          "disagreement_table": "should never leave"},
            "results": {"random": {"four_category": {"n": 1}, "note": "r"}, "all_items": {"x": 1}},
            "disagreements_file": "twcs_batch_X_disagreements_LOCAL.csv (local only)", "caveat": "c"}


def test_public_evaluation_is_whitelisted_and_pseudonymised():
    assert public_evaluation(_report("partial")) is None
    assert public_evaluation(_report("incomplete")) is None
    out = public_evaluation(_report())
    text = json.dumps(out)
    for leak in ("priya", "rahul", "disagreement", "twcs_batch_X", "TO_ANNOTATE", "all_items", "run_id"):
        assert leak not in text, leak
    assert out["agreement"]["annotators"] == ["A1", "A2"] and set(out["coverage"]) == {"A1", "A2"}


def test_export_publishes_only_whitelisted_aggregates(pipeline):
    reports = pipeline.path("reports_dir")
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "evaluation_latest.json").write_text(json.dumps(_report("partial")))
    out = export_public(pipeline)
    app_data = pipeline.root / "app_data"
    assert {p.name for p in app_data.iterdir()} == {"demo.db", "twcs_research_summary.json"}   # no batch yet
    assert out["evaluation"] is False                                   # partial results are not published
    blob = (app_data / "twcs_research_summary.json").read_text() + (app_data / "demo.db").read_bytes().decode(
        "latin-1")
    assert SECRET_TEXT not in blob and "9000000000000000" not in blob   # no tweet text or IDs
    assert not re.search(r"(?<![\d.])\d{15,19}(?![\d.])", (app_data / "twcs_research_summary.json").read_text())
    db = Database(app_data / "demo.db")
    assert db.query("SELECT COUNT(*) n FROM twcs_messages")["n"].iat[0] == 0
    assert db.query("SELECT COUNT(*) n FROM annotations")["n"].iat[0] == 0
    assert set(db.query("SELECT DISTINCT source FROM predictions")["source"]) == {"ticket"}
    s = json.loads((app_data / "twcs_research_summary.json").read_text())
    assert all(d["n"] >= MIN_CELL_N for d in s["daily"]) and s["suppression"]["days_suppressed"] == 1
    assert all(b["total"] >= 40 for b in s["by_brand"])

    (reports / "evaluation_latest.json").write_text(json.dumps(_report()))
    assert export_public(pipeline)["evaluation"] is True
    published = (app_data / "evaluation_latest.json").read_text()
    assert "priya" not in published and '"A1"' in published

    (reports / "evaluation_latest.json").write_text(json.dumps(_report("partial")))
    export_public(pipeline)
    assert not (app_data / "evaluation_latest.json").exists()           # stale evaluation withdrawn

    # an (artificial) annotation batch with a half-labelled sheet: only progress counts are published
    ann = pipeline.path("annotations_dir")
    ann.mkdir(parents=True, exist_ok=True)
    ids = ["9000000000000001", "9000000000000002"]
    pd.DataFrame({"item_id": ids, "text": [SECRET_TEXT, "x"], "label": "", "notes": ""}).to_csv(
        ann / "twcs_batch_X_TO_ANNOTATE.csv", index=False)
    pd.DataFrame({"item_id": ids, "sample_type": "random", "run_id": 1}).to_csv(
        ann / "twcs_batch_X_KEY_do_not_share_with_annotators.csv", index=False)
    pd.DataFrame({"item_id": ids, "label": ["negative", ""]}).to_csv(ann / "twcs_batch_X_labels_priya.csv",
                                                                       index=False)
    assert export_public(pipeline)["annotation_stage"] == "annotation_in_progress"
    status_text = (app_data / "annotation_status.json").read_text()
    status = json.loads(status_text)
    assert set(status) == {"generated_at", "stage", "composition", "annotators"}
    assert status["annotators"] == {"A1": {"labelled": 1, "expected": 2, "pilot_labelled": 0, "pilot_expected": 0,
                                           "main_labelled": 1, "main_expected": 2, "state": "in_progress"}}
    for leak in (SECRET_TEXT, "9000000000000001", "priya", "negative", "twcs_batch_X"):
        assert leak not in status_text, leak

    (app_data / "notes.csv").write_text("x")
    with pytest.raises(RuntimeError, match="outside the public whitelist"):
        export_public(pipeline)


def test_summary_publishes_vader_agreement_as_aggregates_only(pipeline):
    export_public(pipeline)
    s = json.loads((pipeline.root / "app_data" / "twcs_research_summary.json").read_text())
    v = s["vader_agreement"]
    assert v["n"] == 130 and 0 <= v["three_class"] <= 1 and "not accuracy" in v["note"]
    assert SECRET_TEXT not in json.dumps(v)
