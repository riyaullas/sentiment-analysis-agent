"""Build blinded human-annotation batches from the TWCS research sample.

Two clearly separated subsets:
  random   - simple random sample of the scored research sample: supports population-level estimates
  enriched - oversampled rare/ambiguous cases (model-negative with dissatisfaction signals, strongly
             negative, low-confidence, model-positive): improves coverage of 'highly_unsatisfied' but is
             NOT representative and must be reported separately.

Annotators receive only item_id + masked text (no model output) to avoid anchoring bias.
The key file (sample type + model prediction) is kept separately for evaluation.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from ..config import Settings
from ..db.database import Database
from ..logging_utils import get_logger

log = get_logger(__name__)
LABEL_SET = ["positive", "neutral", "negative", "highly_unsatisfied", "unclear"]


def _scored_twcs(db: Database) -> pd.DataFrame:
    return db.query("SELECT m.tweet_id, m.brand, m.created_at, m.text_masked, p.category, p.model_label, "
                    "p.confidence, p.p_negative, p.dissatisfaction_score, p.reasons, p.run_id "
                    "FROM twcs_messages m JOIN latest_predictions p ON p.source='twcs' "
                    "AND p.item_id = CAST(m.tweet_id AS TEXT)")


def select_batch(scored: pd.DataFrame, random_n: int, enriched_n: int, seed: int) -> pd.DataFrame:
    if scored.empty:
        raise ValueError("No scored TWCS messages - run `score --target twcs` first.")
    rnd = scored.sample(n=min(random_n, len(scored)), random_state=seed).assign(sample_type="random")
    rest = scored[~scored["tweet_id"].isin(rnd["tweet_id"])]
    strata = [
        ("enriched_highly_unsatisfied", rest[rest["category"] == "highly_unsatisfied"], 0.35),
        ("enriched_negative_with_signals", rest[(rest["category"] == "negative") & (rest["dissatisfaction_score"] >= 1)], 0.25),
        ("enriched_low_confidence", rest[rest["confidence"] < 0.55], 0.2),
        ("enriched_model_positive", rest[rest["model_label"] == "positive"], 0.2),
    ]
    picked, used = [], set()
    for name, pool, frac in strata:
        pool = pool[~pool["tweet_id"].isin(used)]
        k = min(len(pool), int(round(enriched_n * frac)))
        if k:
            s = pool.sample(n=k, random_state=seed).assign(sample_type=name)
            used.update(s["tweet_id"])
            picked.append(s)
    batch = pd.concat([rnd, *picked], ignore_index=True)
    # shuffle so annotators cannot infer the sample type from position
    batch = batch.sample(frac=1.0, random_state=seed + 1).reset_index(drop=True)
    batch["item_id"] = batch["tweet_id"].astype(str)
    return batch


def build_annotation_batch(settings: Settings, batch_name: str | None = None) -> dict:
    cfg = settings.section("annotation")
    db = Database(settings.path("database"))
    batch = select_batch(_scored_twcs(db), int(cfg["random_n"]), int(cfg["enriched_n"]), int(cfg["random_seed"]))
    batch_name = batch_name or f"twcs_batch_{date.today():%Y%m%d}"
    out_dir = settings.path("annotations_dir")
    out_dir.mkdir(parents=True, exist_ok=True)
    sheet = pd.DataFrame({"item_id": batch["item_id"], "text": batch["text_masked"], "label": "",
                          "notes": ""})
    sheet_path = out_dir / f"{batch_name}_TO_ANNOTATE.csv"
    key_path = out_dir / f"{batch_name}_KEY_do_not_share_with_annotators.csv"
    sheet.to_csv(sheet_path, index=False)
    batch[["item_id", "sample_type", "brand", "created_at", "category", "model_label", "confidence",
           "dissatisfaction_score", "reasons", "run_id"]].to_csv(key_path, index=False)
    counts = batch["sample_type"].value_counts().to_dict()
    log.info("Annotation batch %s: %d items %s", batch_name, len(batch), counts)
    return {"batch": batch_name, "items": len(batch), "by_sample_type": counts,
            "annotate": str(sheet_path), "key": str(key_path),
            "instructions": "docs/annotation_guidelines.md",
            "next": f"Each annotator saves a copy as {batch_name}_labels_<annotatorID>.csv with `label` filled."}
