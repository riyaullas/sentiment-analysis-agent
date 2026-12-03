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
    assert m["total"].sum() == len(df)
    assert set(Q.SENTIMENT_ORDER) <= set(m.columns)


def test_insights_are_descriptive_and_match_the_data(df):
    items = I.overview_insights(df)
    assert items, "expected at least one finding"
    text = " ".join(i["text"] for i in items).lower()
    for causal in ("because", "caused", "leads to", "results in", "due to"):
        assert causal not in text
    cat = next(i for i in items if i["kind"] == "category")
    top = I.group_table(df, "category").query("tickets >= @I.MIN_GROUP_N").iloc[0]
    assert cat["values"]["category"] == top["category"]


def test_small_groups_are_not_reported():
    tiny = pd.DataFrame({
        "category": ["A"] * 5 + ["B"] * 40, "assignment_group": ["G"] * 45,
        "sentiment": ["negative"] * 5 + ["positive"] * 40, "is_open": [False] * 45,
        "is_dissatisfied": [True] * 5 + [False] * 40, "sla_breached": [0] * 45, "reopen_count": [0] * 45,
        "week": pd.Timestamp("2026-06-01"), "opened_at": pd.Timestamp("2026-06-01"),
    })
    items = I.overview_insights(tiny)
    cat = [i for i in items if i["kind"] == "category"]
    assert cat and cat[0]["values"]["category"] == "B"  # A (100% dissatisfied, n=5) is too small to report
