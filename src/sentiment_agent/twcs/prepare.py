"""Derive analysis tables from the raw TWCS CSV without modifying it.

Outputs (data/processed/):
  twcs_customer_messages.parquet - every inbound (customer) tweet with brand, conversation id and
                                   position; author ids kept anonymised as in the source.
  twcs_research_sample.parquet   - seeded simple random sample of customer conversation-opening
                                   messages (the representative research sample).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..config import Settings
from ..logging_utils import get_logger

log = get_logger(__name__)
DATE_FMT = "%a %b %d %H:%M:%S %z %Y"
RAW_DTYPES = {"tweet_id": "int64", "author_id": "string", "inbound": "bool", "created_at": "string",
              "text": "string", "response_tweet_id": "string", "in_response_to_tweet_id": "float64"}


def load_raw(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"TWCS raw CSV not found at {path}. See docs/twcs_provenance.md.")
    log.info("Reading raw TWCS from %s (read-only)", path)
    df = pd.read_csv(path, dtype=RAW_DTYPES)
    expected = set(RAW_DTYPES)
    if set(df.columns) != expected:
        raise ValueError(f"Unexpected TWCS columns: {sorted(df.columns)}")
    df["created_at"] = pd.to_datetime(df["created_at"], format=DATE_FMT, errors="coerce", utc=True)
    log.info("Loaded %d tweets (%d inbound)", len(df), int(df["inbound"].sum()))
    return df


def _first_id(s: str | float | None) -> int | None:
    if s is None or (isinstance(s, float) and np.isnan(s)) or pd.isna(s):
        return None
    return int(str(s).split(",")[0])


def build_customer_messages(df: pd.DataFrame) -> pd.DataFrame:
    """Attach brand + conversation structure to each inbound tweet."""
    author = dict(zip(df["tweet_id"].to_numpy(), df["author_id"].astype(str).to_numpy()))
    inbound = dict(zip(df["tweet_id"].to_numpy(), df["inbound"].to_numpy()))
    parent = {tid: (None if np.isnan(p) else int(p))
              for tid, p in zip(df["tweet_id"].to_numpy(), df["in_response_to_tweet_id"].to_numpy())}
    companies = set(df.loc[~df["inbound"], "author_id"].astype(str))

    def root_of(tid: int) -> int:
        seen = 0
        cur = tid
        while parent.get(cur) is not None and parent[cur] in parent and seen < 500:
            cur = parent[cur]
            seen += 1
        return cur

    cust = df[df["inbound"]].copy()
    brands, roots, depths = [], [], []
    for tid, resp, par, text in zip(cust["tweet_id"].to_numpy(), cust["response_tweet_id"].to_numpy(),
                                    cust["in_response_to_tweet_id"].to_numpy(), cust["text"].to_numpy()):
        brand = None
        r = _first_id(resp)
        if r is not None and author.get(r) in companies:
            brand = author[r]
        if brand is None and not np.isnan(par) and author.get(int(par)) in companies:
            brand = author[int(par)]
        if brand is None:  # fall back to an explicit @mention of a known company handle
            for tok in str(text).split():
                h = tok.lstrip("@").strip(".,:;!?")
                if tok.startswith("@") and h in companies:
                    brand = h
                    break
        root = root_of(int(tid))
        brands.append(brand)
        roots.append(root)
        d = 0
        cur = int(tid)
        while parent.get(cur) is not None and d < 500:
            cur = parent[cur]
            d += 1
        depths.append(d)
    cust["brand"] = pd.array(brands, dtype="string")
    cust["conversation_id"] = roots
    cust["depth"] = depths
    cust["is_opener"] = cust["in_response_to_tweet_id"].isna()
    cust["has_company_reply"] = [(_first_id(r) is not None and author.get(_first_id(r)) in companies)
                                 for r in cust["response_tweet_id"].to_numpy()]
    out = cust[["tweet_id", "author_id", "created_at", "text", "brand", "conversation_id", "depth",
                "is_opener", "has_company_reply"]].reset_index(drop=True)
    log.info("Customer messages: %d (brand resolved for %.1f%%; openers %d)", len(out),
             100 * out["brand"].notna().mean(), int(out["is_opener"].sum()))
    return out


def draw_research_sample(cust: pd.DataFrame, n: int, seed: int) -> pd.DataFrame:
    """Simple random sample of conversation-opening customer messages with a resolved brand.

    Frame: inbound, is_opener, brand known, created 2017-10-01..2017-12-03 (the dense collection
    window; earlier tweets are sparse stragglers). This is the representative research sample.
    """
    frame = cust[cust["is_opener"] & cust["brand"].notna() &
                 (cust["created_at"] >= pd.Timestamp("2017-10-01", tz="UTC"))]
    n = min(n, len(frame))
    sample = frame.sample(n=n, random_state=seed).sort_values("tweet_id").reset_index(drop=True)
    sample["sample_frame_size"] = len(frame)
    log.info("Research sample: %d of %d eligible openers (seed=%d)", n, len(frame), seed)
    return sample


def prepare_twcs(settings: Settings) -> dict:
    raw = load_raw(settings.path("twcs_raw_csv"))
    cust = build_customer_messages(raw)
    out_msgs = settings.path("twcs_customer_messages")
    out_msgs.parent.mkdir(parents=True, exist_ok=True)
    cust.to_parquet(out_msgs, index=False)
    tw = settings.section("twcs")
    sample = draw_research_sample(cust, int(tw["research_sample_size"]), int(tw["random_seed"]))
    sample.to_parquet(settings.path("twcs_research_sample"), index=False)
    stats = {
        "raw_rows": int(len(raw)), "raw_inbound": int(raw["inbound"].sum()),
        "companies": int(raw.loc[~raw["inbound"], "author_id"].nunique()),
        "date_min": str(raw["created_at"].min()), "date_max": str(raw["created_at"].max()),
        "customer_messages": int(len(cust)), "brand_resolved_share": float(cust["brand"].notna().mean()),
        "openers": int(cust["is_opener"].sum()), "research_sample": int(len(sample)),
        "research_frame": int(sample["sample_frame_size"].iloc[0]) if len(sample) else 0,
    }
    log.info("TWCS prepared: %s", stats)
    return stats
