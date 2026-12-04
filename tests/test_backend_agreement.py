"""VADER-vs-RoBERTa agreement is measured, published only as aggregates, and described as agreement."""
import pytest

from sentiment_agent.evaluation.backend_agreement import backend_agreement, vader_engine


def test_agreement_rates_and_matrix():
    texts = ["Thank you, this is wonderful, great help!", "This is terrible and awful, I hate it.",
             "The meeting is at 3 PM."]
    eng = vader_engine()
    got = [r.model_label for r in eng.analyze(texts)]
    out = backend_agreement(texts, got, [r.category for r in eng.analyze(texts)], eng)
    assert out["n"] == 3 and out["three_class"] == 1.0 and out["four_category"] == 1.0
    flipped = backend_agreement(texts, ["negative", "positive", got[2]], ["negative", "positive", got[2]], eng)
    assert flipped["three_class"] == pytest.approx(1 / 3)
    assert sum(sum(r.values()) for r in flipped["matrix_reference_rows"].values()) == 3
    assert "not accuracy" in flipped["note"]
    with pytest.raises(ValueError):
        backend_agreement(texts, got[:2], got, eng)
