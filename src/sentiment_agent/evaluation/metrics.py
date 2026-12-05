"""Evaluation metrics (implemented explicitly so results are transparent and dependency-light)."""
from __future__ import annotations

import math
from collections import Counter
from typing import Sequence


def confusion(y_true: Sequence[str], y_pred: Sequence[str], labels: Sequence[str]) -> list[list[int]]:
    idx = {lab: i for i, lab in enumerate(labels)}
    m = [[0] * len(labels) for _ in labels]
    for t, p in zip(y_true, y_pred):
        if t in idx and p in idx:
            m[idx[t]][idx[p]] += 1
    return m


def per_class(y_true, y_pred, labels) -> dict[str, dict[str, float]]:
    out = {}
    for lab in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == lab and p == lab)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != lab and p == lab)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == lab and p != lab)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        out[lab] = {"precision": prec, "recall": rec, "f1": f1, "support": tp + fn}
    return out


def summary(y_true, y_pred, labels) -> dict:
    n = len(y_true)
    pc = per_class(y_true, y_pred, labels)
    # Macro-F1 averages every class that occurs in the gold labels OR in the predictions. A class the model
    # predicts but humans never used scores F1 = 0 and counts: dropping it would hide those false positives.
    predicted = set(y_pred)
    present = [l for l in labels if pc[l]["support"] > 0 or l in predicted]
    acc = sum(1 for t, p in zip(y_true, y_pred) if t == p) / n if n else 0.0
    def macro(metric: str) -> float:
        return sum(pc[l][metric] for l in present) / len(present) if present else 0.0

    return {
        "n": n, "accuracy": acc,
        "macro_precision": macro("precision"), "macro_recall": macro("recall"),
        "macro_f1": macro("f1"), "macro_classes": present,
        "per_class": pc, "labels": list(labels), "confusion": confusion(y_true, y_pred, labels),
        "accuracy_ci95": wilson_ci(sum(1 for t, p in zip(y_true, y_pred) if t == p), n),
    }


def cohen_kappa(a: Sequence[str], b: Sequence[str]) -> float:
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb.get(k, 0) for k in ca) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def kappa_bootstrap_ci(a: Sequence[str], b: Sequence[str], n_boot: int = 2000, seed: int = 20261130,
                       level: float = 0.95) -> tuple[float, float]:
    """Percentile bootstrap interval for Cohen's kappa (items resampled with replacement)."""
    import random
    n = len(a)
    if n < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    stats = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        k = cohen_kappa([a[i] for i in idx], [b[i] for i in idx])
        if not math.isnan(k):
            stats.append(k)
    if not stats:
        return (float("nan"), float("nan"))
    stats.sort()
    lo_i = int(math.floor((1 - level) / 2 * (len(stats) - 1)))
    hi_i = int(math.ceil((1 + level) / 2 * (len(stats) - 1)))
    return (stats[lo_i], stats[hi_i])


def wilson_ci(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def classification_report(res: dict, title: str = "") -> str:
    """Plain-text report from a summary() result: per-class precision, recall, F1 and support, macro averages,
    accuracy with its Wilson 95% interval, and the confusion matrix (rows = reference, columns = prediction)."""
    labels = res["labels"]
    w = max(12, *(len(l) for l in labels)) + 2
    lines = [title] if title else []
    lines.append(f"{'':<{w}}{'precision':>10}{'recall':>10}{'f1':>10}{'support':>10}")
    for lab in labels:
        c = res["per_class"][lab]
        lines.append(f"{lab:<{w}}{c['precision']:>10.3f}{c['recall']:>10.3f}{c['f1']:>10.3f}{c['support']:>10d}")
    lines.append(f"{'macro avg':<{w}}{res['macro_precision']:>10.3f}{res['macro_recall']:>10.3f}"
                 f"{res['macro_f1']:>10.3f}{res['n']:>10d}   (over {', '.join(res['macro_classes'])})")
    lo, hi = res["accuracy_ci95"]
    lines.append(f"{'accuracy':<{w}}{res['accuracy']:>10.3f}   95% Wilson interval {lo:.3f}-{hi:.3f}, n={res['n']}")
    lines.append("")
    lines.append("confusion (rows = reference label, columns = prediction)")
    lines.append(" " * w + "".join(f"{l[:10]:>12}" for l in labels))
    for lab, row in zip(labels, res["confusion"]):
        lines.append(f"{lab:<{w}}" + "".join(f"{v:>12d}" for v in row))
    return "\n".join(lines)


def annotator_agreement(a: Sequence[str], b: Sequence[str], labels: Sequence[str]) -> dict:
    """How two annotators agree, category by category.

    - confusion: rows = annotator A, columns = annotator B (same item order).
    - per_category: specific agreement 2*n_cc / (n_A,c + n_B,c), the chance both used category c given that one
      did (Fleiss 1971 / Cicchetti & Feinstein 1990). Low values show the categories people find hard to apply.
    - disagreement_pairs: unordered label pairs ranked by how often the annotators split between them.
    """
    m = confusion(a, b, labels)
    ca, cb = Counter(a), Counter(b)
    per_cat = {}
    for i, lab in enumerate(labels):
        denom = ca[lab] + cb[lab]
        per_cat[lab] = {"specific_agreement": (2 * m[i][i] / denom) if denom else None,
                        "count_a": ca[lab], "count_b": cb[lab], "both": m[i][i]}
    pairs = Counter(tuple(sorted((x, y))) for x, y in zip(a, b) if x != y)
    return {"labels": list(labels), "confusion": m, "per_category": per_cat,
            "disagreement_pairs": [{"pair": list(p), "count": c} for p, c in
                                   sorted(pairs.items(), key=lambda kv: (-kv[1], kv[0]))]}
