"""Phase 6: annotation progress and integrity checks, agreement detail, report contents and public status.
Everything here runs on ARTIFICIAL batches in a temp folder; no real tweet or label is read."""
import json

import pandas as pd
import pytest

from sentiment_agent.db.database import Database
from sentiment_agent.evaluation.annotation import LABEL_SET, build_annotation_pack, normalise_label
from sentiment_agent.evaluation.evaluate import run_evaluation
from sentiment_agent.evaluation.metrics import annotator_agreement, classification_report, summary
from sentiment_agent.evaluation.progress import annotation_status, public_annotation_status, write_status
from sentiment_agent.pipeline.export_public import public_evaluation

BATCH = "twcs_batch_TEST"
CATS = ["positive", "neutral", "negative", "highly_unsatisfied"]


@pytest.fixture
def pack(tmp_settings):
    """20 items (12 random, 8 enriched), pilot = first 4 sheet rows, pack for A1 and A2, predictions from a run that
    is newer than the one recorded in the batch key."""
    tmp_settings.raw["annotation"]["pilot_n"] = 4
    ann = tmp_settings.path("annotations_dir")
    ann.mkdir(parents=True, exist_ok=True)
    ids = [str(5000 + i) for i in range(20)]
    pd.DataFrame({"item_id": ids, "sample_type": ["random"] * 12 + ["enriched_low_confidence"] * 8,
                  "category": "neutral", "model_label": "neutral", "run_id": 1}).to_csv(
        ann / f"{BATCH}_KEY_do_not_share_with_annotators.csv", index=False)
    pd.DataFrame({"item_id": ids, "text": [f"made-up text {i}" for i in range(20)], "label": "", "notes": ""}).to_csv(
        ann / f"{BATCH}_TO_ANNOTATE.csv", index=False)
    db = Database(tmp_settings.path("database"))
    db.init_schema()
    db.start_run("m", "rules-v1", "twcs", {})
    run = db.start_run("m", "rules-v1.1", "twcs", {})
    truth = {i: CATS[n % 4] for n, i in enumerate(ids)}
    db.insert_predictions([{"run_id": run, "source": "twcs", "item_id": i, "field": "text", "category": truth[i],
                            "model_label": "negative" if truth[i] == "highly_unsatisfied" else truth[i],
                            "p_negative": .1, "p_neutral": .8, "p_positive": .1, "confidence": .8,
                            "dissatisfaction_score": 0, "reasons": ""} for i in ids])
    build_annotation_pack(tmp_settings, ["A1", "A2"])
    codes = pd.read_csv(ann / f"{BATCH}_ITEMCODES_do_not_share_with_annotators.csv", dtype=str)
    return tmp_settings, ann, dict(zip(codes["item"], codes["item_id"])), truth


def _sheet(ann, a):
    return pd.read_csv(ann / f"{BATCH}_labels_{a}.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")


def _save(ann, a, df):
    df.to_csv(ann / f"{BATCH}_labels_{a}.csv", index=False, encoding="utf-8-sig")


def _fill(ann, a, by_code, truth, rows=None, override=None):
    df = _sheet(ann, a)
    rows = range(len(df)) if rows is None else rows
    for r in rows:
        df.loc[r, "label"] = truth[by_code[df.loc[r, "item"]]]
    for r, v in (override or {}).items():
        df.loc[r, "label"] = v
    _save(ann, a, df)


# ---------------------------------------------------------------- labels typed by people
@pytest.mark.parametrize("raw, expected", [
    ("Positive", "positive"), (" neutral ", "neutral"), ("Highly unsatisfied", "highly_unsatisfied"),
    ("highly-unsatisfied", "highly_unsatisfied"), ("HIGHLY_UNSATISFIED", "highly_unsatisfied"), ("", ""),
    (None, ""), ("nan", ""), ("angry", "angry"), ("neg", "neg"),
])
def test_normalise_label_accepts_formatting_variants_only(raw, expected):
    assert normalise_label(raw) == expected
    assert expected == "" or expected in LABEL_SET or expected in ("angry", "neg")   # no guessing of synonyms


# ---------------------------------------------------------------- progress and integrity
def test_status_before_any_label(pack):
    settings, ann, _, _ = pack
    st = annotation_status(settings)
    assert st["stage"] == "awaiting_annotation" and st["same_items"]
    assert st["composition"]["items"] == 20 and st["composition"]["pilot"] == 4
    assert st["composition"]["evaluated_random"] + st["composition"]["evaluated_enriched"] == 16
    for r in st["annotators"].values():
        assert (r["labelled"], r["pilot_expected"], r["main_expected"], r["state"]) == (0, 4, 16, "not_started")
        assert not r["problems"] and not r["warnings"] and "backup" not in r


def test_progress_counts_backup_and_files_left_untouched(pack):
    settings, ann, by_code, truth = pack
    _fill(ann, "A1", by_code, truth, rows=range(6), override={1: "Highly unsatisfied"})
    before = (ann / f"{BATCH}_labels_A1.csv").read_bytes()
    st = annotation_status(settings)
    r = st["annotators"]["A1"]
    assert (r["labelled"], r["pilot_labelled"], r["main_labelled"], r["state"]) == (6, 4, 2, "in_progress")
    assert st["stage"] == "annotation_in_progress" and st["annotators"]["A2"]["state"] == "not_started"
    assert (ann / f"{BATCH}_labels_A1.csv").read_bytes() == before              # read-only
    backups = list((ann / "backups").glob("*.csv"))
    assert len(backups) == 1 and backups[0].read_bytes() == before
    annotation_status(settings)                                                   # same content: no new copy
    assert len(list((ann / "backups").glob("*.csv"))) == 1


def test_complete_sheets_are_ready_for_evaluation(pack):
    settings, ann, by_code, truth = pack
    for a in ("A1", "A2"):
        _fill(ann, a, by_code, truth)
    st = annotation_status(settings)
    assert st["stage"] == "ready_for_evaluation"
    assert all(r["state"] == "complete" and r["labelled"] == 20 for r in st["annotators"].values())


def test_invalid_labels_are_reported_with_row_numbers(pack):
    settings, ann, by_code, truth = pack
    _fill(ann, "A1", by_code, truth, rows=range(3), override={2: "angry"})
    r = annotation_status(settings)["annotators"]["A1"]
    assert r["state"] == "needs_attention" and r["invalid_rows"] == [3] and r["labelled"] == 2
    assert "invalid label" in r["problems"][0]


@pytest.mark.parametrize("edit, kind, state", [
    (lambda df: df.drop(index=5), "problems", "needs_attention"),                     # row deleted
    (lambda df: pd.concat([df, df.iloc[[0]]]), "problems", "needs_attention"),        # row duplicated
    (lambda df: df.assign(item=df["item"].where(df.index != 3, "T99")), "problems", "needs_attention"),
    (lambda df: df.iloc[::-1], "warnings", "not_started"),                            # re-sorted: harmless
    (lambda df: df.assign(text=df["text"].where(df.index != 2, "pasted over")), "warnings", "not_started"),
])
def test_accidental_edits_are_detected(pack, edit, kind, state):
    settings, ann, _, _ = pack
    _save(ann, "A2", edit(_sheet(ann, "A2")))
    st = annotation_status(settings)
    r = st["annotators"]["A2"]
    assert r[kind], r
    assert r["state"] == state
    if kind == "problems":
        assert st["stage"] == "needs_attention"


def test_force_never_destroys_labels(pack):
    settings, ann, by_code, truth = pack
    build_annotation_pack(settings, ["A1", "A2"], force=True)                     # blank sheets: allowed
    _fill(ann, "A2", by_code, truth, rows=[0])
    with pytest.raises(FileExistsError, match="already contain labels"):
        build_annotation_pack(settings, ["A1", "A2"], force=True)
    assert _sheet(ann, "A2").loc[0, "label"] != ""


def test_public_status_is_counts_only(pack):
    settings, ann, by_code, truth = pack
    (ann / f"{BATCH}_labels_A2.csv").rename(ann / f"{BATCH}_labels_B7.csv")
    _fill(ann, "A1", by_code, truth, rows=range(5), override={4: "angry"})
    status = write_status(settings, publish=True)
    pub = json.loads((settings.root / "app_data" / "annotation_status.json").read_text("utf-8"))
    text = json.dumps(pub)
    for leak in ("T01", "made-up", "label_counts", "invalid_rows", "problems", "warnings", "B7", "backup",
                 "angry", "positive", BATCH):
        assert leak not in text, leak
    assert set(pub["annotators"]) == {"A1", "A2"}
    assert pub["annotators"]["A1"]["labelled"] == status["annotators"]["A1"]["labelled"] == 4
    assert public_annotation_status(status) == pub


# ---------------------------------------------------------------- agreement and metrics
def test_annotator_agreement_per_category_and_pairs():
    a = ["positive", "positive", "negative", "negative", "highly_unsatisfied", "neutral"]
    b = ["positive", "neutral", "negative", "highly_unsatisfied", "negative", "neutral"]
    res = annotator_agreement(a, b, LABEL_SET)
    assert res["confusion"][0] == [1, 1, 0, 0, 0]                       # A said positive twice: B positive, neutral
    pc = res["per_category"]
    assert pc["positive"]["specific_agreement"] == pytest.approx(2 * 1 / 3)
    assert pc["negative"]["specific_agreement"] == pytest.approx(2 * 1 / 4)
    assert pc["highly_unsatisfied"]["specific_agreement"] == 0
    assert pc["unclear"]["specific_agreement"] is None                  # never used: undefined, not 0
    assert res["disagreement_pairs"][0] == {"pair": ["highly_unsatisfied", "negative"], "count": 2}


def test_summary_has_macro_precision_recall_and_report():
    t = ["positive", "negative", "negative", "neutral"]
    p = ["positive", "negative", "neutral", "neutral"]
    s = summary(t, p, CATS)
    assert s["macro_classes"] == ["positive", "neutral", "negative"]   # highly_unsatisfied absent on both sides
    assert s["macro_precision"] == pytest.approx((1 + 0.5 + 1) / 3)
    assert s["macro_recall"] == pytest.approx((1 + 1 + 0.5) / 3)
    rep = classification_report(s, "T")
    assert "macro avg" in rep and "95% Wilson interval" in rep and rep.count("\n") > 8


# ---------------------------------------------------------------- full evaluation on artificial complete sheets
def test_complete_evaluation_records_agreement_mapping_and_leakage(pack):
    settings, ann, by_code, truth = pack
    _fill(ann, "A1", by_code, truth)
    _fill(ann, "A2", by_code, truth, override={6: "unclear", 7: "positive"})
    rep = run_evaluation(settings)
    assert rep["status"] == "complete" and rep["preliminary"] is False
    aa = rep["agreement"]["annotator_agreement"]
    assert (aa["rows"], aa["columns"]) == ("A1", "A2") and sum(map(sum, aa["confusion"])) == 16
    assert rep["label_mapping"]["never"].startswith("model outputs are never used")
    assert rep["leakage_check"]["same_run"] is False and rep["leakage_check"]["batch_scored_by_run"] == [1]
    report_txt = (settings.path("reports_dir") / "evaluation_classification_report.txt").read_text("utf-8")
    assert "random: 4 categories" in report_txt and not report_txt.startswith("PRELIMINARY")
    pub = json.dumps(public_evaluation(rep))
    assert "annotator_agreement" in pub and "label_mapping" in pub and "batch_scored_by_run" not in pub


def test_partial_evaluation_is_marked_preliminary_and_never_published(pack):
    settings, ann, by_code, truth = pack
    _fill(ann, "A1", by_code, truth)
    _fill(ann, "A2", by_code, truth, rows=range(10))
    assert run_evaluation(settings)["status"] == "incomplete"
    rep = run_evaluation(settings, allow_partial=True)
    assert rep["status"] == "partial" and rep["preliminary"] is True
    txt = (settings.path("reports_dir") / "evaluation_classification_report.txt").read_text("utf-8")
    assert txt.startswith("PRELIMINARY")
    assert public_evaluation(rep) is None
