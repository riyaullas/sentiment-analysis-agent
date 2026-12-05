"""Annotation progress and integrity checks (read-only on the annotators' files).

`annotation_status` answers "how far are the annotators, and are their files still valid?" without computing any
agreement or accuracy, so it can be run at any time without peeking at results:
  - per annotator: labelled items (pilot and main round separately), label counts, invalid labels (row numbers),
    and accidental edits compared with the original pack (rows added, deleted or duplicated, item codes changed,
    tweet text altered, rows re-sorted);
  - both annotators must hold exactly the same items;
  - an overall stage: batch_prepared, awaiting_annotation, annotation_in_progress, ready_for_evaluation or
    needs_attention.
Each sheet that contains labels is copied into data/annotations/backups/ (git-ignored) whenever its content
changes, so a later accidental overwrite can be undone.

The full status (annotator codes, row numbers, label counts) stays LOCAL in reports/annotation_status.json.
`public_annotation_status` keeps only progress counts for the public app: no item codes, row numbers, text,
labels or label distributions (an annotator who can see the other's distribution is no longer independent).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ..config import Settings
from ..logging_utils import get_logger
from .annotation import LABEL_SET, item_code_map_path, normalise_label

log = get_logger(__name__)
PUBLIC_STATUS = "annotation_status.json"
STAGES = ("batch_prepared", "awaiting_annotation", "annotation_in_progress", "ready_for_evaluation",
          "needs_attention")


def _read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def _find_batch(ann_dir: Path, batch: str | None) -> str | None:
    if batch:
        return batch
    sheets = sorted(ann_dir.glob("*_TO_ANNOTATE.csv"))
    if len(sheets) > 1:
        raise ValueError(f"Several batches in {ann_dir}; pass --batch.")
    return sheets[0].name.removesuffix("_TO_ANNOTATE.csv") if sheets else None


def _backup(path: Path, ann_dir: Path) -> str | None:
    """Copy a sheet that holds labels into backups/ under its content hash (once per distinct content)."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    target = ann_dir / "backups" / f"{path.stem}__{digest}.csv"
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return target.name


def check_sheet(df: pd.DataFrame, expected_codes: list[str], original_text: dict[str, str],
                pilot_codes: set[str]) -> dict:
    """Progress and integrity of one annotator's sheet. Row numbers are 1-based data rows (header excluded)."""
    problems, warnings = [], []
    if "label" not in df.columns or "item" not in df.columns:
        return {"problems": [f"missing column(s): {sorted({'item', 'label'} - set(df.columns))}"],
                "warnings": [], "labelled": 0, "pilot_labelled": 0, "main_labelled": 0, "label_counts": {},
                "invalid_rows": []}
    codes = df["item"].str.strip()
    dup = sorted(set(codes[codes.duplicated()]))
    if dup:
        problems.append(f"{len(dup)} item code(s) appear more than once, e.g. {dup[:3]}")
    unknown = sorted(set(codes) - set(expected_codes))
    if unknown:
        problems.append(f"{len(unknown)} unknown item code(s) (changed or added rows), e.g. {unknown[:3]}")
    missing = [c for c in expected_codes if c not in set(codes)]
    if missing:
        problems.append(f"{len(missing)} item(s) missing (deleted rows or changed codes), e.g. {missing[:3]}")
    if not dup and not unknown and not missing and list(codes) != list(expected_codes):
        warnings.append("rows are in a different order from the original sheet (harmless: items are matched by "
                        "code)")
    if "text" in df.columns and original_text:
        changed = sum(1 for c, t in zip(codes, df["text"]) if c in original_text
                      and " ".join(str(t).split()) != " ".join(str(original_text[c]).split()))
        if changed:
            warnings.append(f"tweet text differs from the original in {changed} row(s); labels still count, but "
                            "check that the sheet was not sorted or pasted over")
    labels = df["label"].map(normalise_label)
    invalid = [(i + 1, v) for i, v in enumerate(labels) if v and v not in LABEL_SET]
    if invalid:
        problems.append(f"{len(invalid)} invalid label(s) in rows {[r for r, _ in invalid[:10]]}; allowed: "
                        f"{', '.join(LABEL_SET)}")
    ok = labels.isin(LABEL_SET) & codes.isin(expected_codes) & ~codes.duplicated(keep=False)
    is_pilot = codes.isin(pilot_codes)
    return {
        "labelled": int(ok.sum()), "pilot_labelled": int((ok & is_pilot).sum()),
        "main_labelled": int((ok & ~is_pilot).sum()),
        "label_counts": {lab: int(((labels == lab) & ok).sum()) for lab in LABEL_SET},
        "invalid_rows": [r for r, _ in invalid], "problems": problems, "warnings": warnings,
    }


def annotation_status(settings: Settings, batch: str | None = None, backup: bool = True) -> dict:
    """Progress of every annotator on the batch. Never modifies an annotator's file."""
    ann_dir = settings.path("annotations_dir")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    batch = _find_batch(ann_dir, batch) if ann_dir.exists() else None
    if not batch:
        return {"generated_at": now, "stage": "no_batch", "annotators": {}}
    key_path = ann_dir / f"{batch}_KEY_do_not_share_with_annotators.csv"
    sheet = _read(ann_dir / f"{batch}_TO_ANNOTATE.csv")
    key = _read(key_path) if key_path.exists() else pd.DataFrame({"item_id": sheet["item_id"],
                                                                   "sample_type": "random"})
    pilot_path = ann_dir / f"{batch}_PILOT_items.csv"
    pilot_ids = set(_read(pilot_path)["item_id"]) if pilot_path.exists() else set()
    sample = key.set_index("item_id")["sample_type"].map(lambda s: "random" if s == "random" else "enriched")
    composition = {"items": len(key), "random": int((sample == "random").sum()),
                   "enriched": int((sample == "enriched").sum()), "pilot": len(pilot_ids),
                   "pilot_random": int(sample.reindex(sorted(pilot_ids)).eq("random").sum()),
                   "pilot_enriched": int(sample.reindex(sorted(pilot_ids)).eq("enriched").sum())}
    composition["evaluated_random"] = composition["random"] - composition["pilot_random"]
    composition["evaluated_enriched"] = composition["enriched"] - composition["pilot_enriched"]

    code_map = item_code_map_path(ann_dir, batch)
    files = sorted(ann_dir.glob(f"{batch}_labels_*.csv"))
    out = {"generated_at": now, "batch": batch, "composition": composition, "annotators": {},
           "pack": code_map.exists()}
    if not files:
        out["stage"] = "batch_prepared"
        return out
    if code_map.exists():
        codes = _read(code_map)
        expected = codes["item"].tolist()
        to_id = dict(zip(codes["item"], codes["item_id"]))
    else:                              # label files keyed by item_id (no pack)
        expected = sheet["item_id"].tolist()
        to_id = {i: i for i in expected}
    text_by_id = dict(zip(sheet["item_id"], sheet["text"]))
    original = {c: text_by_id.get(to_id[c], "") for c in expected}
    pilot_codes = {c for c in expected if to_id[c] in pilot_ids}

    item_sets = {}
    for f in files:
        ann = f.stem.split("_labels_")[-1]
        df = _read(f)
        if "item" not in df.columns and "item_id" in df.columns:
            df = df.rename(columns={"item_id": "item"})
        res = check_sheet(df, expected, original, pilot_codes)
        res["expected"] = len(expected)
        res["pilot_expected"] = len(pilot_codes)
        res["main_expected"] = len(expected) - len(pilot_codes)
        res["state"] = ("needs_attention" if res["problems"] else
                        "complete" if res["main_labelled"] == res["main_expected"] else
                        "not_started" if res["labelled"] == 0 else "in_progress")
        if backup and res["labelled"]:
            res["backup"] = _backup(f, ann_dir)
        if not re.fullmatch(r"[A-Za-z]{1,3}\d{1,3}", ann):
            res["warnings"].append("annotator code looks like a name; use short codes such as A1")
        item_sets[ann] = set(df["item"].str.strip())
        out["annotators"][ann] = res
    sets = list(item_sets.values())
    out["same_items"] = all(s == sets[0] for s in sets)
    states = [r["state"] for r in out["annotators"].values()]
    if "needs_attention" in states or not out["same_items"]:
        out["stage"] = "needs_attention"
    elif len(states) == 2 and all(s == "complete" for s in states):
        out["stage"] = "ready_for_evaluation"
    elif all(s == "not_started" for s in states):
        out["stage"] = "awaiting_annotation"
    else:
        out["stage"] = "annotation_in_progress"
    return out


def public_annotation_status(status: dict) -> dict:
    """Counts-only copy for the public app: pseudonymised annotators, no codes, rows, labels or distributions."""
    names = {a: f"A{i}" for i, a in enumerate(sorted(status.get("annotators", {})), start=1)}
    keep = ("labelled", "expected", "pilot_labelled", "pilot_expected", "main_labelled", "main_expected", "state")
    return {"generated_at": status.get("generated_at"), "stage": status.get("stage"),
            "composition": status.get("composition", {}),
            "annotators": {names[a]: {k: r.get(k) for k in keep}
                           for a, r in sorted(status.get("annotators", {}).items())}}


def write_status(settings: Settings, batch: str | None = None, publish: bool = False) -> dict:
    """CLI entry: write reports/annotation_status.json (local); with publish=True also the public copy in app_data/."""
    status = annotation_status(settings, batch)
    out = settings.path("reports_dir")
    out.mkdir(parents=True, exist_ok=True)
    (out / PUBLIC_STATUS).write_text(json.dumps(status, indent=2), encoding="utf-8")
    if publish:
        app_data = settings.root / "app_data"
        app_data.mkdir(exist_ok=True)
        (app_data / PUBLIC_STATUS).write_text(json.dumps(public_annotation_status(status), indent=2),
                                              encoding="utf-8")
    for ann, r in status.get("annotators", {}).items():
        log.info("%s: %s, %d/%d labelled (pilot %d/%d, main %d/%d)%s", ann, r["state"], r["labelled"],
                 r["expected"], r["pilot_labelled"], r["pilot_expected"], r["main_labelled"], r["main_expected"],
                 "".join(f"\n  PROBLEM: {p}" for p in r["problems"])
                 + "".join(f"\n  warning: {w}" for w in r["warnings"]))
    log.info("Stage: %s", status["stage"])
    return status
