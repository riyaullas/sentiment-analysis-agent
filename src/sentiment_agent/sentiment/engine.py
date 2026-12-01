"""SentimentEngine: pretrained 3-class model + transparent dissatisfaction layer -> 4 categories.

Output categories:
  positive | neutral | negative | highly_unsatisfied
where highly_unsatisfied = model says negative AND >= min_signals dissatisfaction signals.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Iterable, Sequence

from ..config import Settings, load_settings
from ..logging_utils import get_logger
from .backends import LABELS, SentimentBackend, load_backend
from .dissatisfaction import detect_signals

log = get_logger(__name__)
CATEGORIES = ("positive", "neutral", "negative", "highly_unsatisfied")
RULE_VERSION = "dissatisfaction-rules-v1.1"  # v1.1: signals reported only for negative texts


@dataclass
class SentimentResult:
    text: str
    model_label: str               # raw 3-class model output
    category: str                  # final 4-category output
    p_negative: float
    p_neutral: float
    p_positive: float
    confidence: float
    dissatisfaction_score: int     # number of signals that fired (0..7)
    reasons: list[str] = field(default_factory=list)
    model_name: str = ""
    rule_version: str = RULE_VERSION

    def to_dict(self) -> dict:
        d = asdict(self)
        d["reasons"] = ",".join(self.reasons)
        return d


class SentimentEngine:
    def __init__(self, settings: Settings | None = None, backend: SentimentBackend | None = None):
        self.settings = settings or load_settings()
        cfg = self.settings.section("dissatisfaction")
        self.strong_negative_prob = float(cfg.get("strong_negative_prob", 0.85))
        self.min_signals = int(cfg.get("min_signals", 2))
        self.backend = backend or load_backend(self.settings.section("model"), self.settings.model_local_path)
        log.info("SentimentEngine ready: backend=%s, rules=%s (min_signals=%d, strong_neg=%.2f)",
                 self.backend.name, RULE_VERSION, self.min_signals, self.strong_negative_prob)

    @property
    def model_name(self) -> str:
        return self.backend.name

    def analyze(self, texts: Sequence[str] | Iterable[str]) -> list[SentimentResult]:
        texts = ["" if t is None else str(t) for t in texts]
        if not texts:
            return []
        probs = self.backend.predict_proba(texts)
        results = []
        for text, (pn, pu, pp) in zip(texts, probs):
            idx = max(range(3), key=lambda i: (pn, pu, pp)[i])
            model_label = LABELS[idx]
            category = model_label
            reasons: list[str] = []
            if model_label == "negative":   # the rule layer only applies to model-negative texts
                signals = detect_signals(text, pn, self.strong_negative_prob)
                reasons = signals.reasons
                if signals.count >= self.min_signals:
                    category = "highly_unsatisfied"
            results.append(SentimentResult(
                text=text, model_label=model_label, category=category,
                p_negative=pn, p_neutral=pu, p_positive=pp, confidence=max(pn, pu, pp),
                dissatisfaction_score=len(reasons), reasons=reasons, model_name=self.model_name))
        return results

    def analyze_one(self, text: str) -> SentimentResult:
        return self.analyze([text])[0]
