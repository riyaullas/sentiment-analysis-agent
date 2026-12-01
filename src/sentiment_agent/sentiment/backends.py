"""Pretrained sentiment backends (no training / fine-tuning anywhere in this project).

Every backend returns calibrated-ish class probabilities for (negative, neutral, positive)
and identifies itself, so each stored prediction records exactly which model produced it.
"""
from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Sequence

from ..logging_utils import get_logger
from ..text import preprocess_for_model

log = get_logger(__name__)
LABELS = ("negative", "neutral", "positive")


class SentimentBackend(ABC):
    name: str = "abstract"

    @abstractmethod
    def predict_proba(self, texts: Sequence[str]) -> list[tuple[float, float, float]]:
        """Return (p_negative, p_neutral, p_positive) per text."""


class TransformerBackend(SentimentBackend):
    """cardiffnlp/twitter-roberta-base-sentiment-latest, used off-the-shelf."""

    def __init__(self, model_name: str, local_path: Path | None = None, max_length: int = 256,
                 batch_size: int = 32):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        source = str(local_path) if local_path and Path(local_path).exists() else model_name
        log.info("Loading transformer sentiment model from %s", source)
        self._torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(source)
        self.model = AutoModelForSequenceClassification.from_pretrained(source).eval()
        id2label = {int(k): v.lower() for k, v in self.model.config.id2label.items()}
        # map model output index -> our fixed LABELS order
        self._order = [next(i for i, lab in id2label.items() if lab == want) for want in LABELS]
        self.max_length = max_length
        self.batch_size = batch_size
        self.name = f"{model_name} (pretrained, not fine-tuned)"
        torch.set_num_threads(max(1, torch.get_num_threads()))
        # One forward pass at a time per process: concurrent web sessions otherwise each allocate their
        # own activations (measured: peak RSS ~2.2 GB with 5 parallel sessions vs ~1.3 GB serial) and,
        # on a 2-vCPU host, parallel passes do not increase throughput anyway.
        self._lock = threading.Lock()

    def predict_proba(self, texts: Sequence[str]) -> list[tuple[float, float, float]]:
        out: list[tuple[float, float, float]] = []
        cleaned = [preprocess_for_model(t) or "." for t in texts]
        for start in range(0, len(cleaned), self.batch_size):
            batch = cleaned[start:start + self.batch_size]
            enc = self.tokenizer(batch, return_tensors="pt", truncation=True, max_length=self.max_length,
                                 padding=True)
            with self._lock, self._torch.no_grad():
                probs = self._torch.softmax(self.model(**enc).logits, dim=-1).tolist()
            for p in probs:
                out.append(tuple(round(float(p[i]), 6) for i in self._order))  # type: ignore[arg-type]
        return out


class VaderBackend(SentimentBackend):
    """Lexicon baseline (low-memory fallback)."""

    name = "vaderSentiment 3.3.2 (lexicon baseline)"

    def __init__(self):
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
        self._an = SentimentIntensityAnalyzer()

    def predict_proba(self, texts: Sequence[str]) -> list[tuple[float, float, float]]:
        """Label follows VADER's standard compound rule (+/-0.05); pseudo-probabilities are a monotone
        transform of |compound| for display/thresholding only - they are not calibrated."""
        out = []
        for t in texts:
            c = self._an.polarity_scores(preprocess_for_model(t))["compound"]
            label = self.compound_label(c)
            strength = 0.5 + abs(c) / 2          # 0.5..1.0
            rest = (1 - strength) / 2
            if label == "negative":
                out.append((round(strength, 6), round(rest, 6), round(rest, 6)))
            elif label == "positive":
                out.append((round(rest, 6), round(rest, 6), round(strength, 6)))
            else:
                out.append((0.25, 0.5, 0.25))
        return out

    @staticmethod
    def compound_label(compound: float) -> str:
        return "positive" if compound >= 0.05 else "negative" if compound <= -0.05 else "neutral"


def load_backend(model_cfg: dict, local_path: Path | None) -> SentimentBackend:
    try:
        return TransformerBackend(model_cfg["name"], local_path, model_cfg.get("max_length", 256),
                                  model_cfg.get("batch_size", 32))
    except Exception as exc:  # noqa: BLE001 - we want any load failure to be reported, then handled
        if not model_cfg.get("allow_fallback", True):
            raise
        log.warning("Transformer model unavailable (%s). Falling back to VADER; predictions are labelled.", exc)
        return VaderBackend()
