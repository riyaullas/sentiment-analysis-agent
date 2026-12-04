import math

import pandas as pd
import pytest

from sentiment_agent.evaluation.annotation import select_batch
from sentiment_agent.evaluation.evaluate import build_gold, evaluate_frame, load_labels, run_evaluation
from sentiment_agent.evaluation.metrics import cohen_kappa, summary, wilson_ci


def test_metrics_basic():
    s = summary(["a", "a", "b", "b"], ["a", "b", "b", "b"], ["a", "b"])
    assert s["accuracy"] == 0.75
    assert s["confusion"] == [[1, 1], [0, 2]]
    assert math.isclose(s["per_class"]["a"]["recall"], 0.5)
    assert cohen_kappa(["a", "b"], ["a", "b"]) == 1.0
    lo, hi = wilson_ci(50, 100)
    assert lo < 0.5 < hi


def _scored(n=60):
    cats = ["positive", "neutral", "negative", "highly_unsatisfied"]
    return pd.DataFrame({"tweet_id": range(n), "text_masked": [f"t{i}" for i in range(n)],
                         "category": [cats[i % 4] for i in range(n)],
                         "model_label": [cats[i % 4] if i % 4 < 3 else "negative" for i in range(n)],
                         "confidence": [0.5 + (i % 5) / 10 for i in range(n)],
                         "dissatisfaction_score": [i % 3 for i in range(n)], "brand": "b",
                         "created_at": "2017-10-01", "p_negative": 0.5, "reasons": "", "run_id": 1})


def test_batch_separates_random_and_enriched_without_duplicates():
    b = select_batch(_scored(), random_n=20, enriched_n=20, seed=1)
    assert b["item_id"].is_unique
    assert (b["sample_type"] == "random").sum() == 20
    assert b.loc[b["sample_type"] != "random", "sample_type"].str.startswith("enriched").all()


def test_gold_and_subset_reporting(tmp_path):
    key = pd.DataFrame({"item_id": ["1", "2", "3", "4"], "sample_type": ["random", "random", "enriched_x", "random"],
                        "category": ["negative", "positive", "highly_unsatisfied", "neutral"],
                        "model_label": ["negative", "positive", "negative", "neutral"]})
    a = tmp_path / "b_labels_A1.csv"
    c = tmp_path / "b_labels_A2.csv"
    pd.DataFrame({"item_id": ["1", "2", "3", "4"], "label": ["negative", "positive", "highly_unsatisfied", "neutral"]}).to_csv(a, index=False)
    pd.DataFrame({"item_id": ["1", "2", "3", "4"], "label": ["negative", "neutral", "highly_unsatisfied", "neutral"]}).to_csv(c, index=False)
    labels = load_labels([str(a), str(c)])
    gold, info = build_gold(labels)
    assert info["disagreements"] == 1 and info["gold_items"] == 3
    res = evaluate_frame(gold, key)
    assert set(res) == {"random", "enriched"}          # never pooled
    assert res["random"]["four_category"]["n"] == 2 and res["enriched"]["four_category"]["n"] == 1
    assert res["random"]["four_category"]["accuracy"] == 1.0
    assert res["random"]["gold_basis"] == "agreed only"


def test_invalid_labels_rejected(tmp_path):
    p = tmp_path / "x_labels_a.csv"
    pd.DataFrame({"item_id": ["1"], "label": ["angry"]}).to_csv(p, index=False)
    with pytest.raises(ValueError):
        load_labels([str(p)])


def test_evaluation_waits_for_human_labels(tmp_settings):
    out = run_evaluation(tmp_settings)
    assert out["status"] == "awaiting_human_labels"
