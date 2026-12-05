"""SentimentEngine: pretrained 3-class model + transparent dissatisfaction layer -> 4 categories.

Output categories:
  positive | neutral | negative | highly_unsatisfied
where highly_unsatisfied = model says negative AND (one decisive intensity cue OR >= min_supporting_signals
supporting cues); rules v1.2, see dissatisfaction.assess_intensity.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Iterable, Sequence

from ..config import Settings, load_settings
from ..logging_utils import get_logger
from .backends import LABELS, SentimentBackend, load_backend
from .dissatisfaction import assess_intensity
from .language import likely_non_english

log = get_logger(__name__)
CATEGORIES = ("positive", "neutral", "negative", "highly_unsatisfied")
RULE_VERSION = "dissatisfaction-rules-v1.2"  # v1.2: decisive vs supporting cues (v1.1: 2 of 7 signals)


@dataclass
class SentimentResult:
    text: str
    model_label: str               # raw 3-class model output
    category: str                  # final 4-category output
    p_negative: float
    p_neutral: float
    p_positive: float
    confidence: float
    dissatisfaction_score: int     # number of intensity cues that fired (0..9)
    reasons: list[str] = field(default_factory=list)
    model_name: str = ""
    rule_version: str = RULE_VERSION
    non_english: bool = False      # display caveat only: the model is English-only; never changes the category

    def to_dict(self) -> dict:
        d = asdict(self)
        d["reasons"] = ",".join(self.reasons)
        return d


class SentimentEngine:
    def __init__(self, settings: Settings | None = None, backend: SentimentBackend | None = None):
        self.settings = settings or load_settings()
        cfg = self.settings.section("dissatisfaction")
        self.strong_negative_prob = float(cfg.get("strong_negative_prob", 0.85))
        self.min_signals = int(cfg.get("min_signals", 2))            # Needs review threshold (v1 signals)
        self.min_supporting = int(cfg.get("min_supporting_signals", 3))
        self.backend = backend or load_backend(self.settings.section("model"), self.settings.model_local_path)
        log.info("SentimentEngine ready: backend=%s, rules=%s (min_supporting=%d, strong_neg=%.2f)",
                 self.backend.name, RULE_VERSION, self.min_supporting, self.strong_negative_prob)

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
                cues = assess_intensity(text, pn, self.strong_negative_prob, self.min_supporting)
                reasons = cues.reasons
                if cues.escalate:
                    category = "highly_unsatisfied"
            results.append(SentimentResult(
                text=text, model_label=model_label, category=category,
                p_negative=pn, p_neutral=pu, p_positive=pp, confidence=max(pn, pu, pp),
                dissatisfaction_score=len(reasons), reasons=reasons, model_name=self.model_name,
                non_english=likely_non_english(text)))
        return results

    def analyze_one(self, text: str) -> SentimentResult:
        return self.analyze([text])[0]
