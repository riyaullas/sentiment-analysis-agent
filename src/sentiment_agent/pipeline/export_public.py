"""Export the ONLY artefacts the public web app is allowed to ship (app_data/).

- demo.db                       synthetic tickets + their predictions (no TWCS rows, no annotations)
- twcs_research_summary.json    aggregate statistics of model predictions on the TWCS research sample
                                (counts/percentages only - no tweet text, no ids, no author ids)
- evaluation_latest.json        human-vs-model metrics, if an evaluation has been run (numbers only)

Raw TWCS, the research sample and annotation sheets never leave the local machine.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ..config import Settings
from ..db.database import Database
from ..evaluation.metrics import wilson_ci
from ..logging_utils import get_logger

log = get_logger(__name__)
APP_DATA = "app_data"


def _twcs_summary(db: Database, min_brand_n: int = 40) -> dict | None:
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
    hourly = df.groupby(df["created_at"].dt.hour)["category"].apply(
        lambda s: float(s.isin(["negative", "highly_unsatisfied"]).mean())).to_dict()
    daily = (df.assign(day=df["created_at"].dt.date.astype(str)).groupby("day")["category"]
             .agg(n="size", dissatisfied=lambda s: float(s.isin(["negative", "highly_unsatisfied"]).mean()))
             .reset_index().to_dict(orient="records"))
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
    with sqlite3.connect(src.path) as s_conn, sqlite3.connect(demo_path) as d_conn:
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
    summary = _twcs_summary(src)
    if summary:
        (out / "twcs_research_summary.json").write_text(json.dumps(summary, indent=2, default=str), "utf-8")
    ev = settings.path("reports_dir") / "evaluation_latest.json"
    if ev.exists():
        shutil.copy(ev, out / "evaluation_latest.json")
    result = {"demo_db": str(demo_path), "tickets": int(checks["tickets"].iat[0]),
              "predictions": int(checks["preds"].iat[0]), "twcs_summary": bool(summary),
              "evaluation": ev.exists(), "size_kb": round(demo_path.stat().st_size / 1024, 1)}
    log.info("Public artefacts exported: %s", result)
    return result
