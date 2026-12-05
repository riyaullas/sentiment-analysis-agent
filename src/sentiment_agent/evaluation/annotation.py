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


def normalise_label(value) -> str:
    """Canonical label for what an annotator typed: case, surrounding spaces and the separator inside
    'highly unsatisfied' (space, hyphen or underscore) are ignored, as spreadsheets change them easily.
    Returns '' for an empty cell. Anything else is returned unchanged (lower case), so it fails validation
    instead of being guessed."""
    import re
    if value is None:
        return ""
    s = str(value).strip().lower()
    if s in ("", "nan", "none"):
        return ""
    return re.sub(r"[\s_-]+", "_", s)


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


# ---------------------------------------------------------------- annotator pack
ANNOTATOR_ID = r"[A-Za-z]{1,3}\d{1,3}"


def item_code_map_path(ann_dir, batch: str):
    return ann_dir / f"{batch}_ITEMCODES_do_not_share_with_annotators.csv"


def _has_labels(path) -> bool:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    return "label" in df and df["label"].map(normalise_label).ne("").any()


def _single_batch(ann_dir) -> str:
    sheets = sorted(ann_dir.glob("*_TO_ANNOTATE.csv"))
    if len(sheets) != 1:
        raise ValueError(f"Expected exactly one *_TO_ANNOTATE.csv in {ann_dir}, found {len(sheets)}; pass --batch.")
    return sheets[0].name.removesuffix("_TO_ANNOTATE.csv")


def build_annotation_pack(settings: Settings, annotators: list[str] | None = None, batch: str | None = None,
                          force: bool = False) -> dict:
    """Blind, identical labelling sheets for each annotator, from the EXISTING batch (items and order unchanged).

    Writes, next to the batch (data/annotations/, git-ignored):
      <batch>_labels_<A>.csv          one per annotator: row, pilot, item (code T001..), text, label, notes
      <batch>_PILOT_items.csv         the pilot item IDs (first annotation.pilot_n rows)
      <batch>_ITEMCODES_do_not_share_with_annotators.csv   item code -> tweet item_id
    Annotators see neutral item codes instead of tweet IDs, so they cannot look tweets up, and never see model
    output or the sample type. Existing files are never overwritten unless force=True.
    """
    import re

    annotators = annotators or ["A1", "A2"]
    bad = [a for a in annotators if not re.fullmatch(ANNOTATOR_ID, a)]
    if bad or len(set(annotators)) != len(annotators) or not 1 <= len(annotators) <= 2:
        raise ValueError(f"Use 1-2 distinct short annotator codes such as A1 A2 (not names); got {annotators}")
    ann_dir = settings.path("annotations_dir")
    batch = batch or _single_batch(ann_dir)
    sheet_path = ann_dir / f"{batch}_TO_ANNOTATE.csv"
    key_path = ann_dir / f"{batch}_KEY_do_not_share_with_annotators.csv"
    if not sheet_path.exists() or not key_path.exists():
        raise FileNotFoundError(f"Batch {batch}: sheet or key missing in {ann_dir}")
    sheet = pd.read_csv(sheet_path, dtype={"item_id": str})
    key = pd.read_csv(key_path, dtype={"item_id": str})
    if set(sheet["item_id"]) != set(key["item_id"]) or sheet["item_id"].duplicated().any():
        raise ValueError("Sheet and key do not hold the same unique items; refusing to build a pack.")

    pilot_n = int(settings.section("annotation").get("pilot_n", 50))
    width = len(str(len(sheet)))
    codes = [f"T{i + 1:0{width}d}" for i in range(len(sheet))]
    outputs = {"codes": item_code_map_path(ann_dir, batch), "pilot": ann_dir / f"{batch}_PILOT_items.csv",
               **{a: ann_dir / f"{batch}_labels_{a}.csv" for a in annotators}}
    existing = [p.name for p in outputs.values() if p.exists()]
    if existing and not force:
        raise FileExistsError(f"Refusing to overwrite {existing}. Labels may already be in progress.")
    started = [outputs[a].name for a in annotators if outputs[a].exists() and _has_labels(outputs[a])]
    if started:   # --force may rebuild blank sheets, never destroy human work
        raise FileExistsError(f"{started} already contain labels; refusing to overwrite them even with --force. "
                              "Move them out of the folder first if a rebuild is really intended.")

    pd.DataFrame({"item": codes, "item_id": sheet["item_id"]}).to_csv(outputs["codes"], index=False)
    pd.DataFrame({"item_id": sheet["item_id"].head(pilot_n)}).to_csv(outputs["pilot"], index=False)
    blank = pd.DataFrame({"row": range(1, len(sheet) + 1),
                          "pilot": ["yes" if i < pilot_n else "no" for i in range(len(sheet))],
                          "item": codes, "text": sheet["text"], "label": "", "notes": ""})
    for a in annotators:
        blank.to_csv(outputs[a], index=False, encoding="utf-8-sig")   # BOM: opens correctly in Excel
    log.info("Annotation pack for %s: %s", batch, {k: v.name for k, v in outputs.items()})
    return {"batch": batch, "items": len(sheet), "pilot_items": min(pilot_n, len(sheet)), "annotators": annotators,
            "give_each_annotator": {a: outputs[a].name for a in annotators},
            "never_share": [key_path.name, outputs["codes"].name],
            "instructions": "docs/annotation_guidelines.md"}
