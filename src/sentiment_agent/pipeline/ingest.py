"""Ticket ingestion (CSV -> SQLite) with validation, and TWCS research-sample loading."""
from __future__ import annotations

import pandas as pd

from ..config import Settings
from ..db.database import Database
from ..logging_utils import get_logger
from ..text import mask_for_display

log = get_logger(__name__)

REQUIRED_TICKET_COLUMNS = ["number", "opened_at", "category", "short_description"]
TICKET_COLUMNS = ["number", "opened_at", "caller_id", "department", "location", "contact_type", "category",
                  "subcategory", "issue_key", "cmdb_ci", "short_description", "description", "impact", "urgency",
                  "priority", "state", "assignment_group", "assigned_to", "sla_hours", "sla_breached",
                  "reopen_count", "resolved_at", "closed_at", "close_code", "close_notes", "customer_comment",
                  "customer_comment_at", "gen_intended_tone", "data_origin"]


class IngestionError(ValueError):
    pass


def validate_tickets(df: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in REQUIRED_TICKET_COLUMNS if c not in df.columns]
    if missing:
        raise IngestionError(f"Missing required columns: {missing}")
    df = df.copy()
    for c in TICKET_COLUMNS:
        if c not in df.columns:
            df[c] = None
    df = df[TICKET_COLUMNS]
    bad_dates = pd.to_datetime(df["opened_at"], errors="coerce").isna()
    empty = df["short_description"].isna() | (df["short_description"].astype(str).str.strip() == "")
    dupes = df["number"].duplicated(keep="first")
    rejected = bad_dates | empty | dupes | df["number"].isna()
    if rejected.any():
        log.warning("Rejected %d ticket rows (bad date=%d, empty description=%d, duplicate number=%d)",
                    int(rejected.sum()), int(bad_dates.sum()), int(empty.sum()), int(dupes.sum()))
    df = df[~rejected].copy()
    df["sla_breached"] = df["sla_breached"].map(lambda v: None if pd.isna(v) else int(bool(v) and str(v) != "False"))
    df["data_origin"] = df["data_origin"].fillna("synthetic_demo")
    return df


def ingest_tickets(settings: Settings, csv_path=None) -> dict:
    path = csv_path or settings.path("synthetic_tickets")
    df = validate_tickets(pd.read_csv(path))
    db = Database(settings.path("database"))
    db.init_schema()
    n = db.upsert_frame("tickets", df, key="number")
    log.info("Ingested %d tickets from %s", n, path)
    return {"ingested": n, "source": str(path)}


def load_twcs_sample(settings: Settings, sample_name: str = "research_random_v1") -> dict:
    sample_path = settings.path("twcs_research_sample")
    if not sample_path.exists():
        log.warning("TWCS research sample not found at %s - skipping (public deployments do not ship TWCS).",
                    sample_path)
        return {"loaded": 0, "skipped": True}
    s = pd.read_parquet(sample_path)
    out = pd.DataFrame({
        "tweet_id": s["tweet_id"].astype("int64"),
        "created_at": pd.to_datetime(s["created_at"], utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "brand": s["brand"].astype(str), "conversation_id": s["conversation_id"].astype("int64"),
        "depth": s["depth"].astype(int), "has_company_reply": s["has_company_reply"].astype(int),
        "text_masked": s["text"].map(mask_for_display), "sample_name": sample_name,
    })
    db = Database(settings.path("database"))
    db.init_schema()
    n = db.upsert_frame("twcs_messages", out, key="tweet_id")
    log.info("Loaded %d TWCS research-sample messages", n)
    return {"loaded": n, "sample_name": sample_name}
