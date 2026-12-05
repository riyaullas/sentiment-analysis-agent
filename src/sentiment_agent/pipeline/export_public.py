"""Export the ONLY artefacts the public web app is allowed to ship (app_data/).

- demo.db                       synthetic tickets + their predictions (no TWCS rows, no annotations)
- twcs_research_summary.json    aggregate statistics of model predictions on the TWCS research sample
                                (counts/percentages only - no tweet text, no ids, no author ids)
- evaluation_latest.json        human-vs-model metrics, if an evaluation has been run (numbers only)
- annotation_status.json        annotation progress counts per pseudonymised annotator (no items, labels or text)

Raw TWCS, the research sample and annotation sheets never leave the local machine.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ..config import Settings
from ..db.database import Database
from ..evaluation.metrics import wilson_ci
from ..logging_utils import get_logger

log = get_logger(__name__)
APP_DATA = "app_data"
MIN_CELL_N = 30          # time cells (days, hours) with fewer messages are not published
PUBLIC_FILES = {"demo.db", "twcs_research_summary.json", "evaluation_latest.json", "annotation_status.json"}


def _twcs_summary(db: Database, min_brand_n: int = 40, settings: Settings | None = None) -> dict | None:
    df = db.query("SELECT m.brand, m.created_at, p.category, p.model_label, p.dissatisfaction_score, p.reasons "
                  "FROM twcs_messages m JOIN latest_predictions p ON p.source='twcs' "
                  "AND p.item_id = CAST(m.tweet_id AS TEXT)")
    if df.empty:
        return None
    runs = db.query("SELECT model_name, rule_version, finished_at FROM model_runs WHERE target='twcs' "
                    "ORDER BY run_id DESC LIMIT 1")
    frame = db.query("SELECT COUNT(*) n FROM twcs_messages")["n"].iat[0]
    n = len(df)
    dist = []
    for cat in ["positive", "neutral", "negative", "highly_unsatisfied"]:
        k = int((df["category"] == cat).sum())
        lo, hi = wilson_ci(k, n)
        dist.append({"category": cat, "count": k, "share": k / n, "ci95_low": lo, "ci95_high": hi})
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True)
    by_brand = (df.groupby("brand")["category"].value_counts().unstack(fill_value=0))
    by_brand["total"] = by_brand.sum(axis=1)
    by_brand = by_brand[by_brand["total"] >= min_brand_n]
    for c in ["positive", "neutral", "negative", "highly_unsatisfied"]:
        if c not in by_brand:
            by_brand[c] = 0
    by_brand["dissatisfied_share"] = (by_brand["negative"] + by_brand["highly_unsatisfied"]) / by_brand["total"]
    reasons = df["reasons"].fillna("").str.split(",").explode()
    reasons = reasons[reasons != ""].value_counts().to_dict()
    hours = df.groupby(df["created_at"].dt.hour)["category"].agg(
        n="size", share=lambda s: float(s.isin(["negative", "highly_unsatisfied"]).mean()))
    hourly = hours.loc[hours["n"] >= MIN_CELL_N, "share"].to_dict()
    daily_all = (df.assign(day=df["created_at"].dt.date.astype(str)).groupby("day")["category"]
                 .agg(n="size", dissatisfied=lambda s: float(s.isin(["negative", "highly_unsatisfied"]).mean()))
                 .reset_index())
    daily = daily_all[daily_all["n"] >= MIN_CELL_N].to_dict(orient="records")
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": "Customer Support on Twitter (TWCS), Kaggle v10, DOI 10.34740/kaggle/dsv/8841",
        "licence": "CC BY-NC-SA 4.0 - aggregate statistics only; no tweet text is published",
        "sample": {"design": "simple random sample of customer conversation-opening tweets with a resolved "
                             "brand, created 2017-10-01..2017-12-03", "n_scored": n, "n_loaded": int(frame)},
        "model": runs.to_dict(orient="records")[0] if not runs.empty else None,
        "important": "These are MODEL PREDICTIONS, not human-verified labels.",
        "distribution": dist,
        "by_brand": by_brand.reset_index()[["brand", "total", "positive", "neutral", "negative",
                                            "highly_unsatisfied", "dissatisfied_share"]]
                            .sort_values("total", ascending=False).to_dict(orient="records"),
        "dissatisfaction_signal_counts": reasons,
        "dissatisfied_share_by_hour_utc": hourly,
        "daily": daily,
        "vader_agreement": _vader_agreement(db, settings),
        "suppression": {"min_cell_n": MIN_CELL_N, "min_brand_n": min_brand_n,
                        "days_suppressed": int((daily_all["n"] < MIN_CELL_N).sum()),
                        "hours_suppressed": int((hours["n"] < MIN_CELL_N).sum())},
    }


def _vader_agreement(db: Database, settings: Settings | None) -> dict | None:
    """Aggregate agreement of the live VADER fallback with the stored RoBERTa TWCS predictions (local text only;
    only the rates and counts are published)."""
    from ..evaluation.backend_agreement import backend_agreement, vader_engine
    t = db.query("SELECT m.text_masked AS text, p.model_label, p.category FROM twcs_messages m "
                 "JOIN latest_predictions p ON p.source='twcs' AND p.item_id = CAST(m.tweet_id AS TEXT)")
    if t.empty:
        return None
    return backend_agreement(t["text"].fillna("").tolist(), t["model_label"].tolist(), t["category"].tolist(),
                             vader_engine(settings))


def _pseudonyms(ids) -> dict:
    return {a: f"A{i}" for i, a in enumerate(sorted(set(ids)), start=1)}


def public_evaluation(report: dict) -> dict | None:
    """Whitelisted, pseudonymised copy of evaluation_latest.json for the public app (None = do not publish).

    Only COMPLETE evaluations are published. Annotator IDs become A1/A2; local file names, item IDs and the
    disagreement table never leave the machine. Everything kept is an aggregate (counts, rates, kappa).
    """
    if report.get("status") != "complete":
        return None
    names = _pseudonyms(list((report.get("agreement") or {}).get("annotators", []))
                        + list((report.get("coverage") or {}).keys()))
    ag = report.get("agreement") or {}
    agreement = {k: ag[k] for k in ("kappa_4cat", "kappa_4cat_ci95", "kappa_3class", "kappa_3class_ci95",
                                    "raw_agreement", "double_annotated", "disagreements", "adjudicated",
                                    "gold_items", "unclear_excluded", "note") if k in ag}
    agreement["annotators"] = [names[a] for a in ag.get("annotators", [])]
    if "kappa_by_subset" in ag:
        agreement["kappa_by_subset"] = ag["kappa_by_subset"]
    if "annotator_agreement" in ag:   # aggregate counts only; rows/columns renamed to the pseudonyms
        aa = dict(ag["annotator_agreement"])
        aa["rows"], aa["columns"] = names.get(aa.get("rows"), "A1"), names.get(aa.get("columns"), "A2")
        agreement["annotator_agreement"] = {k: aa[k] for k in ("rows", "columns", "labels", "confusion",
                                                                "per_category", "disagreement_pairs") if k in aa}
    result_keys = ("four_category", "three_class_model_only", "gold_distribution", "gold_basis", "note",
                   "sensitivity_agreed_only")
    results = {sub: {k: v for k, v in res.items() if k in result_keys}
               for sub, res in (report.get("results") or {}).items() if sub in ("random", "enriched")}
    pilot = {k: (report.get("pilot") or {}).get(k) for k in ("items", "kappa_4cat", "kappa_3class",
                                                              "raw_agreement", "note")}
    pred = report.get("predictions") or {}
    return {
        "generated_at": report.get("generated_at"), "status": "complete", "dataset": report.get("dataset"),
        "predictions": {k: pred.get(k) for k in ("model_name", "rule_version")},
        "coverage": {names[a]: {k: c[k] for k in ("labelled", "expected")}
                     for a, c in (report.get("coverage") or {}).items()},
        "pilot": pilot, "agreement": agreement, "results": results, "caveat": report.get("caveat"),
        "label_mapping": report.get("label_mapping"),
        "leakage_check": {k: (report.get("leakage_check") or {}).get(k) for k in ("same_run", "note")},
    }


def export_public(settings: Settings) -> dict:
    root = settings.root
    out = root / APP_DATA
    out.mkdir(exist_ok=True)
    src = Database(settings.path("database"))
    demo_path = out / "demo.db"
    if demo_path.exists():
        demo_path.unlink()
    # copy schema + ticket data + ticket predictions only
    demo = Database(demo_path)
    demo.init_schema()
    # closing(): sqlite3's own context manager only commits; an unclosed handle blocks re-export on Windows
    with closing(sqlite3.connect(src.path)) as s_conn, closing(sqlite3.connect(demo_path)) as d_conn:
        d_conn.execute("PRAGMA foreign_keys = OFF")
        tickets = pd.read_sql_query("SELECT * FROM tickets", s_conn)
        runs = pd.read_sql_query("SELECT * FROM model_runs WHERE target='ticket'", s_conn)
        preds = pd.read_sql_query("SELECT * FROM predictions WHERE source='ticket'", s_conn)
        tickets.to_sql("tickets", d_conn, if_exists="append", index=False)
        runs.to_sql("model_runs", d_conn, if_exists="append", index=False)
        preds.to_sql("predictions", d_conn, if_exists="append", index=False)
        d_conn.commit()
        d_conn.execute("VACUUM")
    checks = demo.query("SELECT (SELECT COUNT(*) FROM twcs_messages) twcs, (SELECT COUNT(*) FROM annotations) ann, "
                        "(SELECT COUNT(*) FROM tickets) tickets, (SELECT COUNT(*) FROM predictions) preds")
    assert int(checks["twcs"].iat[0]) == 0 and int(checks["ann"].iat[0]) == 0, "public DB must not hold TWCS"
    summary = _twcs_summary(src, settings=settings)
    if summary:
        (out / "twcs_research_summary.json").write_text(json.dumps(summary, indent=2, default=str), "utf-8")
    ev = settings.path("reports_dir") / "evaluation_latest.json"
    published_eval = public_evaluation(json.loads(ev.read_text("utf-8"))) if ev.exists() else None
    if published_eval:
        (out / "evaluation_latest.json").write_text(json.dumps(published_eval, indent=2, default=str), "utf-8")
    elif (out / "evaluation_latest.json").exists():
        (out / "evaluation_latest.json").unlink()      # never leave a stale or partial evaluation published
    from ..evaluation.progress import PUBLIC_STATUS, annotation_status, public_annotation_status
    status = annotation_status(settings, backup=False)
    if status.get("stage") != "no_batch":   # counts only: no codes, rows, labels or label distributions
        (out / PUBLIC_STATUS).write_text(json.dumps(public_annotation_status(status), indent=2), "utf-8")
    elif (out / PUBLIC_STATUS).exists():
        (out / PUBLIC_STATUS).unlink()
    unexpected = sorted(p.name for p in out.iterdir() if p.name not in PUBLIC_FILES)
    if unexpected:
        raise RuntimeError(f"app_data/ holds files outside the public whitelist: {unexpected}")
    result = {"demo_db": str(demo_path), "tickets": int(checks["tickets"].iat[0]),
              "predictions": int(checks["preds"].iat[0]), "twcs_summary": bool(summary),
              "evaluation": bool(published_eval), "annotation_stage": status.get("stage"), "size_kb": round(demo_path.stat().st_size / 1024, 1)}
    log.info("Public artefacts exported: %s", result)
    return result
