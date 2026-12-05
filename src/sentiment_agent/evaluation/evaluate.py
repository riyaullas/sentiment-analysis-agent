"""Real-data evaluation: human TWCS labels vs. model predictions.

Rules enforced here
- Only TWCS items with HUMAN labels are used. Synthetic tickets are never evaluated for accuracy.
- Label files are validated against the batch key: unknown or duplicated items are errors, and coverage per
  annotator is reported. Metrics are produced only when every annotator has labelled every non-pilot item
  (unless explicitly run with allow_partial, which is marked in the report).
- Pilot items (discussed between annotators before the main round, see docs/annotation_guidelines.md) are
  EXCLUDED from agreement and accuracy, and reported separately.
- With 2 annotators: Cohen's kappa (with a bootstrap 95% interval) is reported per subset. Gold = items both
  annotators agree on; disagreements are written to a LOCAL file for adjudication, and an optional adjudication
  file resolves them. Results state which gold basis was used and, when adjudication is used, also give the
  agreed-only accuracy as a sensitivity check. More than 2 annotators is rejected rather than silently trimmed.
- Results are reported ONLY per subset: the representative `random` subset and the diagnostic `enriched`
  subset. They are never pooled, because the enriched subset is oversampled and not representative.
- Predictions come from the CURRENT stored TWCS predictions (latest model run), and the report records that
  run's model and rule version. The batch key is used for the sample type only.
"""
from __future__ import annotations

import glob
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ..config import Settings
from ..db.database import Database
from ..logging_utils import get_logger
from .annotation import LABEL_SET, item_code_map_path, normalise_label
from .metrics import annotator_agreement, classification_report, cohen_kappa, kappa_bootstrap_ci, summary

log = get_logger(__name__)
CATS4 = ["positive", "neutral", "negative", "highly_unsatisfied"]
CATS3 = ["positive", "neutral", "negative"]
SUBSETS = ("random", "enriched")
SUBSET_NOTES = {
    "random": "Representative subset: metrics estimate performance on the sample frame (TWCS conversation-opening "
              "tweets, Oct-Dec 2017).",
    "enriched": "Diagnostic subset: oversampled rare and ambiguous cases. NOT representative; use for error "
                "analysis only, never as an overall accuracy.",
}
PILOT_N_DEFAULT = 50
# How predictions are compared with human labels. Written into every report so the mapping is never implicit.
LABEL_MAPPING = {
    "human_labels": "positive, neutral, negative, highly_unsatisfied, unclear (docs/annotation_guidelines.md)",
    "unclear": "excluded from the gold set (no evaluable sentiment); counted in unclear_excluded",
    "four_category": "the system's stored category (model label + dissatisfaction rule) vs the human label, "
                     "same four definitions; no relabelling",
    "three_class_model_only": "the pretrained model's own 3-class label (before rules) vs the human label with "
                              "highly_unsatisfied collapsed to negative: the model cannot output the 4th category, "
                              "so this isolates the model from the rule layer",
    "never": "model outputs are never used as reference labels; human labels are never tuned against",
}


class NoHumanLabels(RuntimeError):
    pass


def collapse(label: str) -> str:
    return "negative" if label == "highly_unsatisfied" else label


def subset_of(sample_type: str) -> str:
    return "random" if sample_type == "random" else "enriched"


# ---------------------------------------------------------------- loading and validation
def _annotator_id(path: str) -> str:
    stem = Path(path).stem
    return stem.split("_labels_")[-1] if "_labels_" in stem else stem


def load_labels(paths: list[str]) -> pd.DataFrame:
    frames = []
    for p in paths:
        df = pd.read_csv(p, dtype={"item_id": str, "item": str}, encoding="utf-8-sig", keep_default_na=False)
        if "item_id" not in df.columns and "item" in df.columns:      # annotator pack: neutral item codes
            batch = Path(p).stem.split("_labels_")[0]
            code_map = item_code_map_path(Path(p).parent, batch)
            if not code_map.exists():
                raise FileNotFoundError(f"{p}: uses item codes but {code_map.name} is missing")
            codes = pd.read_csv(code_map, dtype=str).set_index("item")["item_id"]
            unknown = sorted(set(df["item"].dropna()) - set(codes.index))
            if unknown:
                raise ValueError(f"{p}: unknown item codes {unknown[:5]}")
            df["item_id"] = df["item"].map(codes)
        if "label" not in df.columns or "item_id" not in df.columns:
            raise ValueError(f"{p}: needs 'item_id' (or pack 'item') and 'label' columns")
        df["label"] = df["label"].map(normalise_label)
        bad = df[(df["label"] != "") & ~df["label"].isin(LABEL_SET)]
        if len(bad):
            raise ValueError(f"{p}: invalid labels {sorted(bad['label'].unique())}; allowed {LABEL_SET}")
        df = df[df["label"] != ""]
        dup = df["item_id"][df["item_id"].duplicated()]
        if len(dup):
            raise ValueError(f"{p}: items labelled more than once: {sorted(dup.unique())[:5]}")
        df["annotator_id"] = _annotator_id(p)
        if not is_safe_annotator_id(df["annotator_id"].iat[0] if len(df) else _annotator_id(p)):
            log.warning("Annotator ID %r in %s looks like a name; use short codes such as A1/A2.",
                        _annotator_id(p), Path(p).name)
        df["batch_name"] = Path(p).stem.split("_labels_")[0]
        frames.append(df[["item_id", "label", "annotator_id", "batch_name"] +
                         (["notes"] if "notes" in df.columns else [])])
    if not frames:
        raise NoHumanLabels("No completed annotation files found.")
    labels = pd.concat(frames, ignore_index=True)
    annotators = labels["annotator_id"].unique()
    if len(annotators) > 2:
        raise ValueError(f"Expected 1 or 2 annotators, found {len(annotators)}: {sorted(annotators)}. "
                         "Pass the two label files explicitly with --labels.")
    if labels.duplicated(["item_id", "annotator_id"]).any():
        raise ValueError("The same annotator ID appears in more than one label file.")
    return labels


def validate_against_key(labels: pd.DataFrame, key: pd.DataFrame, pilot: set[str],
                         annotators: list[str] | None = None) -> dict:
    """Reject items that are not in the batch; report coverage of the non-pilot items per annotator
    (including annotators whose file is still empty)."""
    unknown = sorted(set(labels["item_id"]) - set(key["item_id"]))
    if unknown:
        raise ValueError(f"{len(unknown)} labelled items are not in the batch key, e.g. {unknown[:5]}")
    expected = set(key["item_id"]) - pilot
    coverage = {}
    for ann in sorted(set(annotators or []) | set(labels["annotator_id"])):
        done = set(labels.loc[labels["annotator_id"] == ann, "item_id"]) & expected
        coverage[ann] = {"labelled": len(done), "expected": len(expected),
                         "share": round(len(done) / len(expected), 4) if expected else 0.0,
                         "missing": len(expected - done)}
    return coverage


def pilot_items(ann_dir: Path, batch: str, n: int = PILOT_N_DEFAULT) -> tuple[set[str], str]:
    """The pilot is listed in <batch>_PILOT_items.csv, or else is the first n rows of the annotation sheet."""
    listed = ann_dir / f"{batch}_PILOT_items.csv"
    if listed.exists():
        return set(pd.read_csv(listed, dtype={"item_id": str})["item_id"]), listed.name
    sheet = ann_dir / f"{batch}_TO_ANNOTATE.csv"
    if sheet.exists() and n > 0:
        return set(pd.read_csv(sheet, dtype={"item_id": str}, usecols=["item_id"]).head(n)["item_id"]), \
            f"first {n} rows of {sheet.name}"
    return set(), "none"


# ---------------------------------------------------------------- agreement and gold
def _kappa_block(a: list[str], b: list[str]) -> dict:
    lo, hi = kappa_bootstrap_ci(a, b)
    a3, b3 = [collapse(x) for x in a], [collapse(x) for x in b]
    lo3, hi3 = kappa_bootstrap_ci(a3, b3)
    return {"n": len(a), "kappa_4cat": cohen_kappa(a, b) if a else None, "kappa_4cat_ci95": [lo, hi],
            "kappa_3class": cohen_kappa(a3, b3) if a else None, "kappa_3class_ci95": [lo3, hi3],
            "raw_agreement": sum(x == y for x, y in zip(a, b)) / len(a) if a else None}


def build_gold(labels: pd.DataFrame, adjudication: pd.DataFrame | None = None,
               sample_types: pd.Series | None = None) -> tuple[pd.DataFrame, dict]:
    """Gold labels plus agreement info.

    Returns gold with columns item_id, gold, gold_source ('agreed' | 'adjudicated' | 'single').
    'unclear' gold items are dropped. sample_types (item_id -> sample_type) enables per-subset kappa.
    """
    annotators = sorted(labels["annotator_id"].unique())
    info: dict = {"annotators": annotators}
    wide = labels.pivot_table(index="item_id", columns="annotator_id", values="label", aggfunc="first")
    if len(annotators) == 2:
        a, b = annotators
        both = wide[[a, b]].dropna()
        info["double_annotated"] = len(both)
        info.update({k: v for k, v in _kappa_block(both[a].tolist(), both[b].tolist()).items()
                     if k.startswith("kappa") or k == "raw_agreement"})
        if sample_types is not None:
            info["kappa_by_subset"] = {}
            st = both.index.map(lambda i: subset_of(sample_types.get(i, "random")))
            for subset in SUBSETS:
                part = both[st == subset]
                info["kappa_by_subset"][subset] = _kappa_block(part[a].tolist(), part[b].tolist())
        info["annotator_agreement"] = {"rows": a, "columns": b,
                                       **annotator_agreement(both[a].tolist(), both[b].tolist(), LABEL_SET)}
        agree = both[both[a] == both[b]]
        disagree = both[both[a] != both[b]]
        info["disagreements"] = int(len(disagree))
        gold = agree[[a]].rename(columns={a: "gold"}).assign(gold_source="agreed")
        info["adjudicated"] = 0
        if adjudication is not None and len(adjudication):
            adj = adjudication.set_index("item_id")["label"]
            bad = set(adj.index) - set(disagree.index)
            if bad:
                raise ValueError(f"Adjudication may only resolve disagreements; not disagreed: {sorted(bad)[:5]}")
            invalid = set(adj) - set(LABEL_SET)
            if invalid:
                raise ValueError(f"Invalid adjudicated labels {sorted(invalid)}")
            adj_gold = adj.to_frame("gold").assign(gold_source="adjudicated")
            gold = pd.concat([gold, adj_gold])
            info["adjudicated"] = len(adj_gold)
        info["disagreement_table"] = disagree.reset_index().rename(columns={a: f"label_{a}", b: f"label_{b}"})
    else:
        info["note"] = "Single annotator: inter-annotator agreement not measured."
        gold = wide.iloc[:, [0]].rename(columns={wide.columns[0]: "gold"}).dropna().assign(gold_source="single")
    gold.index.name = "item_id"
    info["unclear_excluded"] = int((gold["gold"] == "unclear").sum())
    gold = gold[gold["gold"] != "unclear"].reset_index()
    info["gold_items"] = len(gold)
    return gold, info


# ---------------------------------------------------------------- metrics
def evaluate_frame(gold: pd.DataFrame, frame: pd.DataFrame) -> dict:
    """Metrics per subset. frame: item_id, sample_type, category (4-cat prediction), model_label (3-class)."""
    df = gold.merge(frame, on="item_id", how="inner")
    if "gold_source" not in df:
        df["gold_source"] = "agreed"
    results = {}
    for subset in SUBSETS:
        part = df[df["sample_type"].map(subset_of) == subset]
        if part.empty:
            continue
        res = {
            "four_category": summary(part["gold"].tolist(), part["category"].tolist(), CATS4),
            "three_class_model_only": summary([collapse(x) for x in part["gold"]], part["model_label"].tolist(),
                                              CATS3),
            "gold_distribution": part["gold"].value_counts().to_dict(),
            "gold_basis": "agreed + adjudicated" if (part["gold_source"] == "adjudicated").any()
            else ("single annotator" if (part["gold_source"] == "single").all() else "agreed only"),
            "note": SUBSET_NOTES[subset],
        }
        if (part["gold_source"] == "adjudicated").any():
            agreed = part[part["gold_source"] == "agreed"]
            s = summary(agreed["gold"].tolist(), agreed["category"].tolist(), CATS4)
            res["sensitivity_agreed_only"] = {"n": s["n"], "accuracy": s["accuracy"], "macro_f1": s["macro_f1"]}
        results[subset] = res
    return results


# ---------------------------------------------------------------- orchestration
def _current_predictions(db: Database, item_ids: list[str]) -> tuple[pd.DataFrame, dict]:
    preds = db.query("SELECT p.item_id, p.category, p.model_label, p.run_id, r.model_name, r.rule_version "
                     "FROM latest_predictions p JOIN model_runs r USING(run_id) WHERE p.source='twcs'")
    preds = preds[preds["item_id"].isin(item_ids)]
    missing = sorted(set(item_ids) - set(preds["item_id"]))
    if missing:
        raise ValueError(f"{len(missing)} batch items have no stored TWCS prediction; run `score --target twcs`.")
    runs = preds[["run_id", "model_name", "rule_version"]].drop_duplicates()
    if len(runs) > 1:
        raise ValueError(f"Batch items were scored by different runs {runs['run_id'].tolist()}; rescore first.")
    r = runs.iloc[0]
    return preds, {"run_id": int(r["run_id"]), "model_name": r["model_name"], "rule_version": r["rule_version"]}


def run_evaluation(settings: Settings, label_paths: list[str] | None = None, allow_partial: bool = False) -> dict:
    ann_dir = settings.path("annotations_dir")
    paths = label_paths or sorted(glob.glob(str(ann_dir / "*_labels_*.csv")))
    if not paths:
        msg = ("No human labels yet. Annotate the *_TO_ANNOTATE.csv batch in data/annotations/ "
               "(see docs/annotation_guidelines.md), save as <batch>_labels_<annotator>.csv, then rerun.")
        log.warning(msg)
        return {"status": "awaiting_human_labels", "message": msg}
    labels = load_labels(paths)
    batches = sorted({Path(p).stem.split("_labels_")[0] for p in paths})
    if len(batches) != 1:
        raise ValueError(f"Label files come from different batches: {sorted(batches)}")
    batch = batches[0]
    key_path = ann_dir / f"{batch}_KEY_do_not_share_with_annotators.csv"
    if not key_path.exists():
        raise FileNotFoundError(f"Annotation key {key_path.name} not found; cannot map items to sample types.")
    key = pd.read_csv(key_path, dtype={"item_id": str})
    pilot, pilot_source = pilot_items(ann_dir, batch, int(settings.section("annotation").get("pilot_n",
                                                                                             PILOT_N_DEFAULT)))
    coverage = validate_against_key(labels, key, pilot, [_annotator_id(p) for p in paths])
    complete = bool(coverage) and all(c["missing"] == 0 for c in coverage.values())
    if labels.empty:
        return {"status": "awaiting_human_labels", "coverage": coverage,
                "message": "Label files exist but no item has been labelled yet."}
    if not complete and not allow_partial:
        log.warning("Annotation incomplete: %s", coverage)
        return {"status": "incomplete", "coverage": coverage,
                "message": "Metrics are produced only when every annotator has labelled every non-pilot item."}

    main = labels[~labels["item_id"].isin(pilot)]
    pilot_labels = labels[labels["item_id"].isin(pilot)]
    adj_path = ann_dir / f"{batch}_adjudicated.csv"
    adjudication = pd.read_csv(adj_path, dtype={"item_id": str}) if adj_path.exists() else None
    if adjudication is not None:
        adjudication["label"] = adjudication["label"].map(normalise_label)
    sample_types = key.set_index("item_id")["sample_type"]
    gold, agreement = build_gold(main, adjudication, sample_types)
    disagreements = agreement.pop("disagreement_table", None)

    preds, provenance = _current_predictions(Database(settings.path("database")), key["item_id"].tolist())
    leakage = _leakage_check(key, provenance)
    frame = key[["item_id", "sample_type"]].merge(preds[["item_id", "category", "model_label"]], on="item_id")
    results = evaluate_frame(gold, frame)

    pilot_info = {"items": len(pilot), "source": pilot_source}
    if len(pilot_labels["annotator_id"].unique()) == 2:
        _, pinfo = build_gold(pilot_labels)
        pinfo.pop("disagreement_table", None)
        pilot_info.update({k: pinfo.get(k) for k in ("kappa_4cat", "kappa_3class", "raw_agreement")})
    pilot_info["note"] = "Pilot items were discussed between annotators; excluded from agreement and accuracy."

    report = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "status": "complete" if complete else "partial",
              "dataset": "TWCS (real customer tweets), human-labelled subset", "batch": batch,
              "predictions": provenance, "coverage": coverage, "pilot": pilot_info,
              "agreement": agreement, "results": results,
              "label_mapping": LABEL_MAPPING, "leakage_check": leakage,
              "preliminary": not complete,
              "caveat": "Pretrained model predictions compared with human labels. Synthetic tickets excluded. "
                        "Random and enriched subsets are never pooled."}

    out = settings.path("reports_dir")
    out.mkdir(parents=True, exist_ok=True)
    text = [("PRELIMINARY - annotation incomplete; not a result\n" if not complete else "")
            + f"Batch {batch} | model {provenance['model_name']} | rules {provenance['rule_version']} | "
              f"generated {report['generated_at']}"]
    for subset, res in results.items():
        text.append(classification_report(res["four_category"], f"\n== {subset}: 4 categories (model + rules)"))
        text.append(classification_report(res["three_class_model_only"], f"\n== {subset}: 3 classes (model only)"))
    (out / "evaluation_classification_report.txt").write_text("\n".join(text), encoding="utf-8")
    if disagreements is not None and len(disagreements):
        # LOCAL ONLY (git-ignored, never exported): item IDs and labels, no text.
        d = disagreements.merge(key[["item_id", "sample_type"]], on="item_id", how="left")
        d["in_pilot"] = d["item_id"].isin(pilot)
        d.to_csv(out / f"{batch}_disagreements_LOCAL.csv", index=False)
        report["disagreements_file"] = f"{batch}_disagreements_LOCAL.csv (local only)"

    db = Database(settings.path("database"))
    db.init_schema()
    with db.connect() as conn:
        for _, r in labels.iterrows():
            conn.execute("INSERT OR REPLACE INTO annotations (item_id, annotator_id, label, notes, batch_name) "
                         "VALUES (?,?,?,?,?)", (r["item_id"], r["annotator_id"], r["label"], r.get("notes"),
                                                r["batch_name"]))
        for subset, res in results.items():
            conn.execute("INSERT INTO evaluation_runs (model_run_id, subset, n_items, metrics_json) VALUES (?,?,?,?)",
                         (provenance["run_id"], subset, res["four_category"]["n"], json.dumps(res)))
    (out / "evaluation_latest.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    log.info("Evaluation written to %s", out / "evaluation_latest.json")
    return report


def _leakage_check(key: pd.DataFrame, provenance: dict) -> dict:
    """Was the evaluated system changed after the batch was drawn? The batch key records the run that scored it.
    A later run is allowed (the rules may have been fixed for reasons unrelated to the batch), but the report says
    so, because any rule change informed by these items would leak the test set into the system."""
    drawn = sorted({int(r) for r in key["run_id"].dropna()}) if "run_id" in key else []
    same = drawn == [provenance["run_id"]]
    return {"batch_scored_by_run": drawn, "evaluated_run": provenance["run_id"], "same_run": same,
            "note": "Evaluated with the run that drew the batch." if same else
                    "The system was re-scored after the batch was drawn. Valid only if no rule or model change was "
                    "informed by items in this batch; record the reason for the re-score in the methodology."}


def is_safe_annotator_id(name: str) -> bool:
    """Annotator IDs end up in reports; they should be short codes such as A1, not names."""
    return bool(re.fullmatch(r"[A-Za-z]{1,3}\d{1,3}", name))
