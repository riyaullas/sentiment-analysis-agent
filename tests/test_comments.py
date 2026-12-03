"""Synthetic customer comments: unchanged ticket facts, diversity, tone style and context consistency."""
import hashlib
import re
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from sentiment_agent.config import load_settings
from sentiment_agent.sentiment.dissatisfaction import _shouting
from sentiment_agent.tickets import comments as CM
from sentiment_agent.tickets.generator import generate_tickets

ROOT = Path(__file__).resolve().parents[1]
DEMO_DB = ROOT / "app_data" / "demo.db"
# SHA-256 of every non-comment column of the configured 1,000-ticket dataset, recorded from the v0.2 generator
# (the one that built app_data/demo.db) before the comment redesign.
V02_NON_COMMENT_SHA256 = "a369e19fc88bc3fdecd4211429c3e891531fad1cfe5255b1e41764c873f9341d"
OPEN_STATES = {"New", "In Progress", "On Hold"}


@pytest.fixture(scope="module")
def tickets() -> pd.DataFrame:
    cfg = load_settings().section("tickets")
    return generate_tickets(int(cfg["n_tickets"]), int(cfg["random_seed"]), cfg["start_date"], cfg["end_date"])


@pytest.fixture(scope="module")
def commented(tickets) -> pd.DataFrame:
    c = tickets.dropna(subset=["customer_comment"]).copy()
    c["is_open"] = c["state"].isin(OPEN_STATES)
    c["wait_h"] = (pd.to_datetime(c["customer_comment_at"]) - pd.to_datetime(c["opened_at"])).dt.total_seconds() / 3600
    return c


def _non_comment(df: pd.DataFrame) -> pd.DataFrame:
    d = df[[c for c in df.columns if c != "customer_comment"]].copy()
    for c in d.columns:
        d[c] = d[c].map(lambda v: "" if pd.isna(v) else str(int(v)) if isinstance(v, bool) else str(v))
    return d


# ---------------------------------------------------------------- ticket facts are unchanged
def test_non_comment_fields_match_v02_fingerprint(tickets):
    digest = hashlib.sha256(_non_comment(tickets).to_csv(index=False).encode()).hexdigest()
    assert digest == V02_NON_COMMENT_SHA256


@pytest.mark.skipif(not DEMO_DB.exists(), reason="app_data/demo.db not built")
def test_non_comment_fields_identical_to_tracked_demo_db(tickets):
    with sqlite3.connect(f"file:{DEMO_DB}?mode=ro", uri=True) as con:
        db = pd.read_sql("SELECT * FROM tickets ORDER BY number", con)
    gen = tickets.sort_values("number").reset_index(drop=True)
    assert len(gen) == len(db) == 1000
    for col in [c for c in gen.columns if c != "customer_comment"]:
        a, b = gen[col], db[col]
        if col in ("sla_hours", "impact", "urgency", "reopen_count", "sla_breached"):
            assert (a.astype(float).values == b.astype(float).values).all(), col
        else:
            assert (a.fillna("").astype(str).values == b.fillna("").astype(str).values).all(), col


def test_comment_stream_is_separate_and_deterministic(tickets):
    again = generate_tickets(1000, 20261130, "2026-06-01", "2026-11-30")
    assert again["customer_comment"].fillna("").equals(tickets["customer_comment"].fillna(""))
    a, b = CM.comment_rng(1, "INC0010001"), CM.comment_rng(1, "INC0010002")
    assert a.random() != b.random()


# ---------------------------------------------------------------- diversity
def test_comments_are_diverse(commented):
    texts = commented["customer_comment"]
    assert texts.nunique() / len(texts) >= 0.95
    assert texts.value_counts().max() <= 3


ISSUE_TERMS = {
    "vpn_drop": r"VPN|GlobalProtect", "wifi_floor": r"Wi-Fi", "laptop_slow": r"laptop|boot|freez|fan",
    "printer": r"print", "monitor": r"monitor|screen|display|dock|flicker", "outlook_sync": r"Outlook|inbox|email",
    "teams_calls": r"Teams|headset|camera|meeting|call", "software_install": r"install|software|application",
    "password_reset": r"account|log in|password|locked|reset", "shared_drive": r"shared drive|folder|access",
    "mailbox_full": r"mailbox|email|quota", "db_slow": r"report|database|quer|dashboard",
    "sap_login": r"SAP", "payroll_portal": r"payslip|payroll|reimbursement|claim|portal",
    "phishing": r"email|link|laptop|scan|security", "mfa": r"MFA|Authenticator|sign.in|phone",
}


def test_comments_name_their_own_issue(commented):
    hits = commented.apply(lambda r: bool(re.search(ISSUE_TERMS[r["issue_key"]], r["customer_comment"], re.I)),
                           axis=1)
    assert hits.mean() >= 0.97, commented.loc[~hits, "customer_comment"].head().tolist()


# ---------------------------------------------------------------- tone style
def test_shouting_and_exclamations_only_in_highly_unsatisfied(commented):
    calm = commented[commented["gen_intended_tone"] != "highly_unsatisfied"]
    assert not calm["customer_comment"].map(_shouting).any()
    assert not calm["customer_comment"].str.contains("!!").any()
    assert (calm["customer_comment"].str.count("!") < 3).all()


def test_tone_wording_matches_intended_tone(commented):
    fixed = "|".join(re.escape(p) for v in CM.ISSUE_PHRASES.values() for p in v["fixed"])
    complaint = r"unacceptable|fed up|escalat|complaint|frustrat|too long|proper fix"
    pos = commented[commented["gen_intended_tone"] == "positive"]["customer_comment"]
    neg = commented[commented["gen_intended_tone"].isin(["negative", "highly_unsatisfied"])]["customer_comment"]
    assert not pos.str.contains(complaint, case=False).any()
    assert not neg.str.contains(fixed, case=False).any()
    hu = commented[commented["gen_intended_tone"] == "highly_unsatisfied"]["customer_comment"]
    assert hu.str.contains(r"escalat|supervisor|complaint|team lead", case=False).all()


# ---------------------------------------------------------------- ticket-context consistency
def test_fixed_and_closed_claims_only_on_resolved_tickets(commented):
    fixed = "|".join(re.escape(p) for v in CM.ISSUE_PHRASES.values() for p in v["fixed"])
    closed = r"marked resolved|marked this resolved|closed without a fix|whoever closed|fix didn't hold|after the fix"
    open_ = commented[commented["is_open"]]["customer_comment"]
    assert not open_.str.contains(fixed, case=False).any()
    assert not open_.str.contains(closed, case=False).any()


def test_reopen_remarks_only_when_reopened(commented):
    reopen = r"reopen|second time|third time|fourth time|\bTWICE\b|closed it once"
    never = commented[commented["reopen_count"] == 0]["customer_comment"]
    assert not never.str.contains(reopen, case=False).any()


def test_delay_complaints_only_when_justified(commented):
    delay = (r"without a real fix|there's no update|is too long|no meaningful progress|well before now|"
             r"nobody has fixed|of waiting is ridiculous|for a basic fix|and still no solution|longer than I hoped|"
             r"took a while|not the fastest")
    justified = (commented["wait_h"] >= 3) & (commented["sla_breached"].astype(bool)
                                              | (commented["is_open"] & (commented["wait_h"] > commented["sla_hours"])))
    unjustified = commented[~justified]["customer_comment"]
    assert not unjustified.str.contains(delay, case=False).any()


def test_stated_waiting_time_matches_ticket(commented):
    for _, r in commented.iterrows():
        m = re.search(r"(\d+) (hours|days)", r["customer_comment"])
        if not m or not re.search(r"been|waiting|ago|of waiting|still no", r["customer_comment"]):
            continue
        stated_h = int(m.group(1)) * (24 if m.group(2) == "days" else 1)
        assert abs(stated_h - r["wait_h"]) <= max(1, 0.25 * r["wait_h"]) + 12, (r["number"], r["customer_comment"])


def test_compose_rejects_unknown_tone():
    ctx = CM.CommentContext(tone="angry", issue_key="vpn_drop", noun="the VPN", agent="A", is_open=True,
                            reopens=0, sla_breached=False, sla_hours=8, wait_hours=1, wave=False, location="Pune")
    with pytest.raises(ValueError):
        CM.compose(ctx, CM.comment_rng(1, "x"))
