"""Batch scoring: run the SentimentEngine on rows that have no prediction for the current model+rules."""
from __future__ import annotations

import time

from ..config import Settings
from ..db.database import Database
from ..logging_utils import get_logger
from ..sentiment.engine import RULE_VERSION, SentimentEngine

log = get_logger(__name__)


def _pending(db: Database, source: str, model_name: str, limit: int | None):
    already = ("SELECT p.item_id || '|' || p.field FROM predictions p JOIN model_runs r USING(run_id) "
               "WHERE p.source=? AND r.model_name=? AND r.rule_version=?")
    if source == "ticket":
        sql = (f"SELECT number AS item_id, 'description' AS field, short_description || '. ' || "
               f"COALESCE(description,'') AS text FROM tickets "
               f"UNION ALL SELECT number, 'customer_comment', customer_comment FROM tickets "
               f"WHERE customer_comment IS NOT NULL")
    else:
        sql = "SELECT CAST(tweet_id AS TEXT) AS item_id, 'text' AS field, text_masked AS text FROM twcs_messages"
    df = db.query(f"SELECT * FROM ({sql}) WHERE item_id || '|' || field NOT IN ({already})",
                  (source, model_name, RULE_VERSION))
    return df.head(limit) if limit else df


def score(settings: Settings, target: str = "all", limit: int | None = None,
          engine: SentimentEngine | None = None) -> dict:
    db = Database(settings.path("database"))
    db.init_schema()
    engine = engine or SentimentEngine(settings)
    summary = {}
    for source in (["ticket", "twcs"] if target == "all" else ["ticket" if target == "tickets" else "twcs"]):
        todo = _pending(db, source, engine.model_name, limit)
        if todo.empty:
            log.info("No pending %s items for %s", source, engine.model_name)
            summary[source] = 0
            continue
        run_id = db.start_run(engine.model_name, RULE_VERSION, source,
                              {"dissatisfaction": settings.section("dissatisfaction")})
        t0 = time.time()
        written = 0
        chunk = 256
        for start in range(0, len(todo), chunk):
            part = todo.iloc[start:start + chunk]
            results = engine.analyze(part["text"].tolist())
            rows = []
            for (_, r), res in zip(part.iterrows(), results):
                d = res.to_dict()
                rows.append({"run_id": run_id, "source": source, "item_id": r["item_id"], "field": r["field"],
                             **{k: d[k] for k in ("category", "model_label", "p_negative", "p_neutral", "p_positive",
                                                  "confidence", "dissatisfaction_score", "reasons")}})
            written += db.insert_predictions(rows)
            log.info("%s: scored %d/%d (%.1f items/s)", source, written, len(todo), written / (time.time() - t0))
        db.finish_run(run_id, written)
        summary[source] = written
    return {"scored": summary, "model": engine.model_name, "rule_version": RULE_VERSION}
