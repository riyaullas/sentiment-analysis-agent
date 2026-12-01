import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sentiment_agent.config import Settings, load_settings  # noqa: E402
from sentiment_agent.sentiment.backends import SentimentBackend  # noqa: E402


class FakeBackend(SentimentBackend):
    """Deterministic keyword backend for fast tests (no model download)."""
    name = "fake-backend"

    def predict_proba(self, texts):
        out = []
        for t in texts:
            tl = (t or "").lower()
            if any(w in tl for w in ("unacceptable", "not working", "still", "worst", "frustrat", "disappoint",
                                     "ridiculous", "broken", "fail", "joke", "fed up", "not happy")):
                out.append((0.9, 0.07, 0.03))
            elif any(w in tl for w in ("thank", "great", "perfect", "appreciate", "excellent")):
                out.append((0.03, 0.07, 0.9))
            else:
                out.append((0.1, 0.8, 0.1))
        return out


@pytest.fixture
def fake_backend():
    return FakeBackend()


@pytest.fixture
def tmp_settings(tmp_path) -> Settings:
    base = load_settings()
    raw = copy.deepcopy(base.raw)
    for k in ("twcs_customer_messages", "twcs_research_sample", "synthetic_tickets", "database",
              "annotations_dir", "reports_dir", "logs_dir"):
        raw["paths"][k] = str(tmp_path / Path(raw["paths"][k]).name)
    raw["tickets"]["n_tickets"] = 200
    return Settings(raw=raw, root=tmp_path)
