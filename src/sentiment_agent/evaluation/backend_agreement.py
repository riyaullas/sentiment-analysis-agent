"""How often the live VADER fallback agrees with the stored RoBERTa predictions.

Agreement is NOT accuracy: neither backend's output is ground truth. It measures how far results from the
low-memory live backend can differ from the stored predictions the dashboards show. Accuracy comes only from
the human-labelled evaluation.
"""
from __future__ import annotations

from typing import Sequence

from ..config import Settings
from ..sentiment.engine import RULE_VERSION, SentimentEngine

CATS4 = ["positive", "neutral", "negative", "highly_unsatisfied"]


def vader_engine(settings: Settings | None = None) -> SentimentEngine:
    from ..sentiment.backends import VaderBackend
    return SentimentEngine(settings, backend=VaderBackend())


def backend_agreement(texts: Sequence[str], ref_labels: Sequence[str], ref_categories: Sequence[str],
                      engine: SentimentEngine) -> dict:
    """Share of items where `engine` matches the reference 3-class label and 4-category result."""
    if not (len(texts) == len(ref_labels) == len(ref_categories)):
        raise ValueError("texts, labels and categories must have the same length")
    n = len(texts)
    if n == 0:
        return {"n": 0, "three_class": None, "four_category": None}
    res = engine.analyze(list(texts))
    three = sum(r.model_label == l for r, l in zip(res, ref_labels)) / n
    four = sum(r.category == c for r, c in zip(res, ref_categories)) / n
    matrix = {ref: {c: 0 for c in CATS4} for ref in CATS4}
    for r, ref in zip(res, ref_categories):
        if ref in matrix and r.category in matrix[ref]:
            matrix[ref][r.category] += 1
    return {"n": n, "three_class": three, "four_category": four, "compared_backend": engine.model_name,
            "rule_version": RULE_VERSION, "matrix_reference_rows": matrix,
            "note": "Agreement with stored RoBERTa predictions, not accuracy: neither is ground truth."}
