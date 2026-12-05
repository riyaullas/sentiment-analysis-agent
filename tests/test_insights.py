"""Overview insight summaries: computed from the data, descriptive only, and respecting minimum group sizes."""
from pathlib import Path

import pandas as pd
import pytest

from sentiment_agent.analytics import insights as I
from sentiment_agent.analytics import queries as Q
from sentiment_agent.db.database import Database

DEMO = Path(__file__).resolve().parents[1] / "app_data" / "demo.db"
pytestmark = pytest.mark.skipif(not DEMO.exists(), reason="app_data/demo.db not built")


@pytest.fixture(scope="module")
def df():
    return Q.load_ticket_sentiment(Database(DEMO))


def test_group_table_matches_raw_counts(df):
    g = I.group_table(df, "category").set_index("category")
    assert g["tickets"].sum() == len(df)
    net = df[df["category"] == "Network"]
    assert g.loc["Network", "dissatisfied_share"] == pytest.approx(net["is_dissatisfied"].mean())
    assert g.loc["Network", "open_highly_unsatisfied"] == ((net["sentiment"] == "highly_unsatisfied")
                                                          & net["is_open"]).sum()


def test_monthly_trend_sums_to_all_tickets(df):
    m = I.monthly_trend(df)
    assert m["all_tickets"].sum() == len(df)
    assert m["total"].sum() == df["has_feedback"].sum()          # the share's denominator: tickets with feedback
    assert set(Q.SENTIMENT_ORDER) <= set(m.columns)


def test_insights_are_descriptive_and_match_the_data(df):
    items = I.overview_insights(df)
    assert items, "expected at least one finding"
    text = " ".join(i["text"] for i in items).lower()
    for causal in ("because", "caused", "leads to", "results in", "due to"):
        assert causal not in text
    cat = next(i for i in items if i["kind"] == "category")
    top = I.group_table(df, "category").query("with_feedback >= @I.MIN_GROUP_N").iloc[0]
    assert cat["values"]["category"] == top["category"]


def test_small_groups_are_not_reported():
    tiny = pd.DataFrame({
        "category": ["A"] * 5 + ["B"] * 40, "assignment_group": ["G"] * 45,
        "sentiment": ["negative"] * 5 + ["positive"] * 40, "is_open": [False] * 45,
        "is_dissatisfied": [1.0] * 5 + [0.0] * 40, "has_feedback": [True] * 45,
        "sla_breached": [0] * 45, "reopen_count": [0] * 45,
        "week": pd.Timestamp("2026-06-01"), "opened_at": pd.Timestamp("2026-06-01"),
    })
    items = I.overview_insights(tiny)
    cat = [i for i in items if i["kind"] == "category"]
    assert cat and cat[0]["values"]["category"] == "B"  # A (100% dissatisfied, n=5) is too small to report


# ---------------------------------------------------------------- customer sentiment needs a customer comment (Phase 5)
def test_tickets_without_comment_have_no_customer_sentiment(df):
    none = df[~df["has_feedback"]]
    assert len(none) > 0 and df["has_feedback"].sum() > 0
    assert (none["sentiment"] == Q.NO_FEEDBACK).all()
    assert none["is_dissatisfied"].isna().all()                    # excluded from every share
    assert none["issue_tone"].notna().all()                         # the description's tone is kept, separately
    fb = df[df["has_feedback"]]
    assert fb["sentiment"].isin(Q.SENTIMENT_ORDER).all()
    assert fb["is_dissatisfied"].notna().all()


def test_dissatisfied_share_uses_feedback_denominator(df):
    k = Q.kpis(df)
    fb = df[df["has_feedback"]]
    expected = fb["sentiment"].isin(["negative", "highly_unsatisfied"]).sum() / len(fb)
    assert k["dissatisfied_share"] == pytest.approx(expected)
    assert k["with_feedback"] == len(fb) and k["tickets"] == len(df)
    assert k["highly_unsatisfied"] == (fb["sentiment"] == "highly_unsatisfied").sum()
    dist = Q.sentiment_distribution(df)
    assert dist["count"].sum() == len(fb) and dist["share"].sum() == pytest.approx(1.0)


def test_weekly_trend_separates_volume_from_feedback(df):
    w = Q.weekly_trend(df)
    assert w["all_tickets"].sum() == len(df)
    assert w["total"].sum() == df["has_feedback"].sum()
    share = (w["negative"] + w["highly_unsatisfied"]) / w["total"]
    assert w["dissatisfied_share"].tolist() == pytest.approx(share.tolist())


def test_group_n_counts_tickets_with_feedback(df):
    g = I.group_table(df, "category").set_index("category")
    net = df[df["category"] == "Network"]
    assert g.loc["Network", "with_feedback"] == net["has_feedback"].sum()
    assert g.loc["Network", "tickets"] == len(net)


def test_resolution_median_reports_what_it_cannot_include(df):
    k = Q.kpis(df)
    assert k["resolved_n"] + k["unresolved_n"] == len(df)
    assert k["unresolved_n"] == df["resolved_at"].isna().sum()


def test_built_in_associations_are_disclosed(df):
    """The generator makes dissatisfied comments likelier after SLA breaches and reopens (generator._tone):
    findings about those fields must say the association is built into the synthetic data."""
    items = [i for i in I.overview_insights(df) if i["kind"] == "association"]
    assert items
    for i in items:
        assert i.get("built_in") and "built into the synthetic data" in i["text"].lower()


def test_review_flag_never_changes_stored_sentiment(df):
    """needs_review is computed beside the prediction: for every ticket with feedback the sentiment shown is the
    stored category from the database, flagged or not."""
    raw = Database(DEMO).query("SELECT number, sentiment, sentiment_field FROM ticket_sentiment").set_index("number")
    fb = df[df["has_feedback"]].set_index("number")
    assert (fb["sentiment"] == raw.loc[fb.index, "sentiment"]).all()
    assert not df.loc[~df["has_feedback"], "needs_review"].any()      # no comment, nothing to review
    assert (df["needs_review"] == df["review_signals"].ne("")).all()


def test_monthly_share_is_nan_not_an_error_without_feedback(df):
    one = df[df["opened_at"].dt.date == pd.Timestamp("2026-08-01").date()]
    assert len(one) and not one["has_feedback"].any()
    m = I.monthly_trend(one)
    assert m["total"].iat[0] == 0 and m["all_tickets"].iat[0] == len(one) and pd.isna(m["dissatisfied_share"].iat[0])
