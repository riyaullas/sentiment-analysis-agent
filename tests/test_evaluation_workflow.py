"""Evaluation workflow on ARTIFICIAL labels (no real annotations exist): pilot exclusion, validation,
completeness gate, adjudication, per-subset kappa, provenance and local-only disagreement file."""
import json
import math

import pandas as pd
import pytest

from sentiment_agent.db.database import Database
from sentiment_agent.evaluation.evaluate import build_gold, load_labels, run_evaluation
from sentiment_agent.evaluation.metrics import cohen_kappa, kappa_bootstrap_ci, summary

CATS = ["positive", "neutral", "negative", "highly_unsatisfied"]
BATCH = "twcs_batch_TEST"


@pytest.fixture
def setup(tmp_settings):
    """60-item batch: 40 random + 20 enriched; sheet order puts 10 pilot items first; stale + current runs."""
    tmp_settings.raw["annotation"]["pilot_n"] = 10
    ann = tmp_settings.path("annotations_dir")
    ann.mkdir(parents=True, exist_ok=True)
    ids = [str(1000 + i) for i in range(60)]
    key = pd.DataFrame({"item_id": ids, "sample_type": ["random"] * 40 + ["enriched_highly_unsatisfied"] * 20,
                        "category": "neutral", "model_label": "neutral", "run_id": 1})   # stale key predictions
    key.to_csv(ann / f"{BATCH}_KEY_do_not_share_with_annotators.csv", index=False)
    pd.DataFrame({"item_id": ids, "text": "x", "label": "", "notes": ""}).to_csv(
        ann / f"{BATCH}_TO_ANNOTATE.csv", index=False)
    db = Database(tmp_settings.path("database"))
    db.init_schema()
    old = db.start_run("m", "rules-v1", "twcs", {})
    db.insert_predictions([{"run_id": old, "source": "twcs", "item_id": i, "field": "text", "category": "neutral",
                            "model_label": "neutral", "p_negative": .1, "p_neutral": .8, "p_positive": .1,
                            "confidence": .8, "dissatisfaction_score": 0, "reasons": ""} for i in ids])
    new = db.start_run("m", "rules-v1.1", "twcs", {})
    truth = {i: CATS[n % 4] for n, i in enumerate(ids)}
    db.insert_predictions([{"run_id": new, "source": "twcs", "item_id": i, "field": "text", "category": truth[i],
                            "model_label": "negative" if truth[i] == "highly_unsatisfied" else truth[i],
                            "p_negative": .1, "p_neutral": .8, "p_positive": .1, "confidence": .8,
                            "dissatisfaction_score": 0, "reasons": ""} for i in ids])
    return tmp_settings, ann, ids, truth


def _write(ann, annot, labels: dict):
    pd.DataFrame({"item_id": list(labels), "label": list(labels.values())}).to_csv(
        ann / f"{BATCH}_labels_{annot}.csv", index=False)


def test_pilot_excluded_and_predictions_from_current_run(setup):
    settings, ann, ids, truth = setup
    a = dict(truth)
    b = dict(truth)
    for i in ids[:10]:                     # annotators disagree ONLY on pilot items
        b[i] = "positive" if a[i] != "positive" else "neutral"
    _write(ann, "A1", a)
    _write(ann, "A2", b)
    rep = run_evaluation(settings)
    assert rep["status"] == "complete"
    assert rep["pilot"]["items"] == 10 and rep["pilot"]["kappa_4cat"] < 0.5
    assert rep["agreement"]["kappa_4cat"] == 1.0 and rep["agreement"]["disagreements"] == 0
    assert rep["predictions"]["rule_version"] == "rules-v1.1"      # not the stale key/old run
    assert rep["results"]["random"]["four_category"]["accuracy"] == 1.0
    assert rep["results"]["random"]["four_category"]["n"] == 30    # 40 random minus 10 pilot
    assert set(rep["results"]) == {"random", "enriched"}
    assert set(rep["agreement"]["kappa_by_subset"]) == {"random", "enriched"}
    saved = json.loads((settings.path("reports_dir") / "evaluation_latest.json").read_text())
    assert saved["status"] == "complete"


def test_metrics_wait_until_every_annotator_is_complete(setup):
    settings, ann, ids, truth = setup
    _write(ann, "A1", truth)
    _write(ann, "A2", {i: truth[i] for i in ids[:45]})
    rep = run_evaluation(settings)
    assert rep["status"] == "incomplete" and rep["coverage"]["A2"]["missing"] == 15
    assert not (settings.path("reports_dir") / "evaluation_latest.json").exists()
    assert run_evaluation(settings, allow_partial=True)["status"] == "partial"


def test_disagreements_written_locally_without_text_and_adjudication_used(setup):
    settings, ann, ids, truth = setup
    a, b = dict(truth), dict(truth)
    flipped = ids[10:16]                   # 6 non-pilot random items disagree
    for i in flipped:
        b[i] = "positive" if a[i] != "positive" else "neutral"
    _write(ann, "A1", a)
    _write(ann, "A2", b)
    rep = run_evaluation(settings)
    assert rep["agreement"]["disagreements"] == 6
    assert rep["results"]["random"]["four_category"]["n"] == 24
    d = pd.read_csv(settings.path("reports_dir") / f"{BATCH}_disagreements_LOCAL.csv", dtype={"item_id": str})
    assert set(d["item_id"]) == set(flipped) and "text" not in d.columns
    pd.DataFrame({"item_id": flipped, "label": [truth[i] for i in flipped]}).to_csv(
        ann / f"{BATCH}_adjudicated.csv", index=False)
    rep = run_evaluation(settings)
    r = rep["results"]["random"]
    assert r["gold_basis"] == "agreed + adjudicated" and r["four_category"]["n"] == 30
    assert r["sensitivity_agreed_only"]["n"] == 24
    pd.DataFrame({"item_id": [ids[20]], "label": ["positive"]}).to_csv(ann / f"{BATCH}_adjudicated.csv", index=False)
    with pytest.raises(ValueError, match="only resolve disagreements"):
        run_evaluation(settings)


def test_label_files_are_validated(setup, tmp_path):
    settings, ann, ids, truth = setup
    _write(ann, "A1", {**truth, "999999": "neutral"})
    _write(ann, "A2", truth)
    with pytest.raises(ValueError, match="not in the batch key"):
        run_evaluation(settings)
    p = tmp_path / "x_labels_A1.csv"
    pd.DataFrame({"item_id": ["1", "1"], "label": ["neutral", "negative"]}).to_csv(p, index=False)
    with pytest.raises(ValueError, match="more than once"):
        load_labels([str(p)])
    files = []
    for n in range(3):
        f = tmp_path / f"y_labels_A{n}.csv"
        pd.DataFrame({"item_id": ["1"], "label": ["neutral"]}).to_csv(f, index=False)
        files.append(str(f))
    with pytest.raises(ValueError, match="Expected 1 or 2 annotators"):
        load_labels(files)


def test_unclear_gold_items_are_excluded():
    labels = pd.DataFrame({"item_id": ["1", "2", "1", "2"], "label": ["unclear", "neutral", "unclear", "neutral"],
                           "annotator_id": ["A1", "A1", "A2", "A2"], "batch_name": "b"})
    gold, info = build_gold(labels)
    assert list(gold["item_id"]) == ["2"] and info["unclear_excluded"] == 1


def test_macro_f1_counts_classes_only_the_model_predicted():
    s = summary(["a", "a", "b", "b"], ["a", "a", "b", "c"], ["a", "b", "c"])
    # class c was never in the gold labels but was predicted once: it counts with F1 = 0
    assert math.isclose(s["macro_f1"], (1.0 + 2 / 3 + 0.0) / 3)


def test_kappa_interval_brackets_the_estimate():
    a = ["p", "n", "p", "n", "p", "p", "n", "n", "p", "n"] * 5
    b = ["p", "n", "p", "p", "p", "n", "n", "n", "p", "n"] * 5
    lo, hi = kappa_bootstrap_ci(a, b, n_boot=500)
    assert lo <= cohen_kappa(a, b) <= hi and 0 <= lo < hi <= 1


# ---------------------------------------------------------------- annotator pack
def test_pack_is_blind_ordered_and_never_overwrites(setup):
    from sentiment_agent.evaluation.annotation import build_annotation_pack
    settings, ann, ids, truth = setup
    out = build_annotation_pack(settings, ["A1", "A2"])
    assert out["items"] == 60 and out["pilot_items"] == 10
    sheet = pd.read_csv(ann / f"{BATCH}_labels_A1.csv", dtype=str, encoding="utf-8-sig")
    assert list(sheet.columns) == ["row", "pilot", "item", "text", "label", "notes"]   # no model output / subset
    assert not set(sheet["item"]) & set(ids)                                          # tweet IDs hidden
    codes = pd.read_csv(ann / f"{BATCH}_ITEMCODES_do_not_share_with_annotators.csv", dtype=str)
    assert list(codes["item_id"]) == ids                                              # original order kept
    assert (sheet["pilot"] == "yes").sum() == 10 and list(sheet["pilot"][:10]) == ["yes"] * 10
    assert pd.read_csv(ann / f"{BATCH}_labels_A2.csv", dtype=str, encoding="utf-8-sig").equals(sheet)
    with pytest.raises(FileExistsError):
        build_annotation_pack(settings, ["A1", "A2"])
    with pytest.raises(ValueError, match="short annotator codes"):
        build_annotation_pack(settings, ["Priya", "A2"], force=True)


def test_pack_sheets_flow_into_evaluation(setup):
    from sentiment_agent.evaluation.annotation import build_annotation_pack
    settings, ann, ids, truth = setup
    build_annotation_pack(settings, ["A1", "A2"])
    rep = run_evaluation(settings)
    assert rep["status"] == "awaiting_human_labels" and rep["coverage"]["A2"]["labelled"] == 0
    codes = pd.read_csv(ann / f"{BATCH}_ITEMCODES_do_not_share_with_annotators.csv", dtype=str)
    by_code = dict(zip(codes["item"], codes["item_id"]))
    for a in ("A1", "A2"):
        f = ann / f"{BATCH}_labels_{a}.csv"
        sheet = pd.read_csv(f, dtype=str, encoding="utf-8-sig")
        sheet["label"] = sheet["item"].map(lambda c: truth[by_code[c]])
        sheet.to_csv(f, index=False)
    rep = run_evaluation(settings)
    assert rep["status"] == "complete" and rep["agreement"]["kappa_4cat"] == 1.0
    assert rep["results"]["random"]["four_category"]["n"] == 30
    bad = ann / f"{BATCH}_labels_A1.csv"
    s = pd.read_csv(bad, dtype=str)
    s.loc[0, "item"] = "T999"
    s.to_csv(bad, index=False)
    with pytest.raises(ValueError, match="unknown item codes"):
        run_evaluation(settings)
