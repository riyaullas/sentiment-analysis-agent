"""Real-data evaluation: human TWCS labels vs. model predictions.

Rules enforced here
- Only TWCS items with HUMAN labels are used. Synthetic tickets are never evaluated for accuracy.
- With >=2 annotators: inter-annotator agreement (Cohen's kappa) is reported, and gold = items where
  annotators agree (disagreements are listed for adjudication). With 1 annotator: gold = that label,
  and the report says agreement is unmeasured.
- Results are reported separately for the representative `random` subset and the `enriched` subset.
- Two views: 4-category (incl. highly_unsatisfied) and the collapsed 3-class view, where
  highly_unsatisfied counts as negative - so the model and the rule layer can be judged separately.
"""
from __future__ import annotations

import glob
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ..config import Settings
from ..db.database import Database
from ..logging_utils import get_logger
from .annotation import LABEL_SET
from .metrics import cohen_kappa, summary

log = get_logger(__name__)
CATS4 = ["positive", "neutral", "negative", "highly_unsatisfied"]
CATS3 = ["positive", "neutral", "negative"]


class NoHumanLabels(RuntimeError):
    pass


def collapse(label: str) -> str:
    return "negative" if label == "highly_unsatisfied" else label


def load_labels(paths: list[str]) -> pd.DataFrame:
    frames = []
    for p in paths:
        df = pd.read_csv(p, dtype={"item_id": str})
        if "label" not in df.columns:
            raise ValueError(f"{p}: missing 'label' column")
        annot = Path(p).stem.split("_labels_")[-1] if "_labels_" in Path(p).stem else Path(p).stem
        df["label"] = df["label"].astype(str).str.strip().str.lower().replace({"nan": ""})
        bad = df[(df["label"] != "") & ~df["label"].isin(LABEL_SET)]
        if len(bad):
            raise ValueError(f"{p}: invalid labels {sorted(bad['label'].unique())}; allowed {LABEL_SET}")
        df = df[df["label"] != ""]
        df["annotator_id"] = annot
        df["batch_name"] = Path(p).stem.split("_labels_")[0]
        frames.append(df[["item_id", "label", "annotator_id", "batch_name"] +
                         (["notes"] if "notes" in df.columns else [])])
    if not frames:
        raise NoHumanLabels("No completed annotation files found.")
    return pd.concat(frames, ignore_index=True)


def build_gold(labels: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    annotators = sorted(labels["annotator_id"].unique())
    info: dict = {"annotators": annotators}
    wide = labels.pivot_table(index="item_id", columns="annotator_id", values="label", aggfunc="first")
    if len(annotators) >= 2:
        a, b = annotators[:2]
        both = wide[[a, b]].dropna()
        info["kappa_4cat"] = cohen_kappa(both[a].tolist(), both[b].tolist())
        info["kappa_3class"] = cohen_kappa([collapse(x) for x in both[a]], [collapse(x) for x in both[b]])
        info["double_annotated"] = len(both)
        agree = both[both[a] == both[b]]
        info["disagreements"] = int(len(both) - len(agree))
        gold = agree[[a]].rename(columns={a: "gold"})
    else:
        info["kappa_4cat"] = None
        info["note"] = "Single annotator: inter-annotator agreement not measured."
        gold = wide.iloc[:, [0]].rename(columns={wide.columns[0]: "gold"}).dropna()
    gold = gold[gold["gold"] != "unclear"].reset_index()
    info["gold_items"] = len(gold)
    return gold, info


def evaluate_frame(gold: pd.DataFrame, key: pd.DataFrame) -> dict:
    df = gold.merge(key, on="item_id", how="inner")
    results = {}
    for subset, part in [("random", df[df["sample_type"] == "random"]),
                         ("enriched", df[df["sample_type"] != "random"]), ("all_items", df)]:
        if part.empty:
            continue
        results[subset] = {
            "four_category": summary(part["gold"].tolist(), part["category"].tolist(), CATS4),
            "three_class_model_only": summary([collapse(x) for x in part["gold"]], part["model_label"].tolist(),
                                              CATS3),
            "gold_distribution": part["gold"].value_counts().to_dict(),
        }
        if subset == "random":
            results[subset]["note"] = "Representative subset: metrics estimate performance on the sample frame."
        elif subset == "enriched":
            results[subset]["note"] = "Enriched (oversampled) subset: NOT representative; use for error analysis."
    return results


def run_evaluation(settings: Settings, label_paths: list[str] | None = None) -> dict:
    ann_dir = settings.path("annotations_dir")
    paths = label_paths or sorted(glob.glob(str(ann_dir / "*_labels_*.csv")))
    if not paths:
        msg = ("No human labels yet. Annotate the *_TO_ANNOTATE.csv batch in data/annotations/ "
               "(see docs/annotation_guidelines.md), save as <batch>_labels_<annotator>.csv, then rerun.")
        log.warning(msg)
        return {"status": "awaiting_human_labels", "message": msg}
    labels = load_labels(paths)
    keys = sorted(glob.glob(str(ann_dir / "*_KEY_do_not_share_with_annotators.csv")))
    if not keys:
        raise FileNotFoundError("Annotation key file not found; cannot map items to sample type/predictions.")
    key = pd.concat([pd.read_csv(k, dtype={"item_id": str}) for k in keys]).drop_duplicates("item_id", keep="last")
    gold, agreement = build_gold(labels)
    results = evaluate_frame(gold, key)
    report = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "dataset": "TWCS (real customer tweets), human-labelled subset",
              "model": key["run_id"].iloc[0] if "run_id" in key else None,
              "agreement": agreement, "results": results,
              "caveat": "Pretrained model predictions compared with human labels. Synthetic tickets excluded."}
    db = Database(settings.path("database"))
    db.init_schema()
    with db.connect() as conn:
        for _, r in labels.iterrows():
            conn.execute("INSERT OR REPLACE INTO annotations (item_id, annotator_id, label, notes, batch_name) "
                         "VALUES (?,?,?,?,?)", (r["item_id"], r["annotator_id"], r["label"], r.get("notes"),
                                                r["batch_name"]))
        for subset, res in results.items():
            conn.execute("INSERT INTO evaluation_runs (subset, n_items, metrics_json) VALUES (?,?,?)",
                         (subset, res["four_category"]["n"], json.dumps(res)))
    out = settings.path("reports_dir")
    out.mkdir(parents=True, exist_ok=True)
    (out / "evaluation_latest.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    log.info("Evaluation written to %s", out / "evaluation_latest.json")
    return report
