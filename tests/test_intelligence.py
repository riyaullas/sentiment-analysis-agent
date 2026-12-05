"""Phase 5 group 2: ITSM priority ordering (separate from sentiment) and recurring-issue grouping."""
from pathlib import Path

import pandas as pd
import pytest

from sentiment_agent.analytics import queries as Q
from sentiment_agent.db.database import Database

DEMO = Path(__file__).resolve().parents[1] / "app_data" / "demo.db"
needs_demo = pytest.mark.skipif(not DEMO.exists(), reason="app_data/demo.db not built")
T0 = pd.Timestamp("2026-01-01 08:00")


@pytest.fixture(scope="module")
def demo():
    return Q.load_ticket_sentiment(Database(DEMO))


NOW = T0 + pd.Timedelta(days=60)              # the moment open tickets are measured at
SLA = {1: 4, 2: 8, 3: 24, 4: 72, 5: 120}       # hours, as in the demo generator


def _ticket(number, prio, *, open_=True, over=-1.0, sentiment="neutral", score=0.0, opened_days=0):
    """One ticket that is `over` hours past its SLA (negative = time left): at NOW if open, at resolution if not."""
    sla = SLA[prio]
    if open_:
        opened, resolved = NOW - pd.Timedelta(hours=sla + over), pd.NaT
    else:
        opened = T0 + pd.Timedelta(days=opened_days)
        resolved = opened + pd.Timedelta(hours=sla + over)
    return {"number": number, "priority": f"{prio} - X", "impact": None, "urgency": None, "opened_at": opened,
            "sla_hours": sla, "resolved_at": resolved, "is_open": open_, "sla_breached": over > 0,
            "sentiment": sentiment, "dissatisfaction_score": score, "p_negative": score / 10}


def _frame(*rows):
    return Q.add_itsm_fields(pd.DataFrame(rows), now=NOW)


def _order(df, mode="Follow-up order"):
    return Q.sort_tickets(df, mode)["number"].tolist()


# ---------------------------------------------------------------- priority parsing
@pytest.mark.parametrize("priority, impact, urgency, expected", [
    ("1 - Critical", None, None, 1), ("5 - Planning", None, None, 5), (" 3 - Moderate", 1, 1, 3),
    (None, 1, 1, 1), (None, 2, 2, 3), (None, 3, 3, 5), ("High", 1, 2, 2), ("", "2", "3", 4),
    (None, None, None, 9), ("unknown", 7, 7, 9), ("12 - odd", None, None, 9),
])
def test_priority_rank_reads_field_then_matrix(priority, impact, urgency, expected):
    assert Q.priority_rank(priority, impact, urgency) == expected


@needs_demo
def test_demo_priorities_and_sla_agree_with_stored_flags(demo):
    assert set(demo["priority_rank"]) <= {1, 2, 3, 4, 5}
    assert (demo["priority_rank"] == demo["priority"].str[0].astype(int)).all()
    # the computed overdue hours must agree with the generator's own sla_breached flag on every ticket
    assert ((demo["sla_over_hours"] > 0) == demo["sla_breached"].astype(bool)).all()


# ---------------------------------------------------------------- follow-up order
def test_open_p1_within_sla_before_breached_p5_with_strong_signals():
    df = _frame(_ticket("T5", 5, over=48, sentiment="highly_unsatisfied", score=9),
                _ticket("T1", 1, over=-2))
    assert _order(df) == ["T1", "T5"]


def test_same_priority_breached_before_within_sla():
    df = _frame(_ticket("A", 3, over=-5, sentiment="highly_unsatisfied", score=9), _ticket("B", 3, over=1))
    assert _order(df) == ["B", "A"]


def test_closed_p1_after_open_p5():
    df = _frame(_ticket("C1", 1, open_=False, over=10), _ticket("O5", 5, over=-1))
    assert _order(df) == ["O5", "C1"]


def test_same_priority_and_breach_longest_overdue_first():
    df = _frame(_ticket("A", 2, over=3), _ticket("B", 2, over=30), _ticket("C", 2, over=10))
    assert _order(df) == ["B", "C", "A"]


def test_dissatisfaction_only_breaks_remaining_ties():
    df = _frame(_ticket("A", 2, over=5, sentiment="negative", score=2),
                _ticket("B", 2, over=5, sentiment="highly_unsatisfied", score=6),
                _ticket("C", 2, over=5, sentiment="positive"))
    assert _order(df) == ["B", "A", "C"]


def test_full_ties_are_broken_by_ticket_number_for_any_input_order():
    rows = [_ticket(n, 3, over=2, sentiment="negative", score=1) for n in ("INC3", "INC1", "INC2")]
    assert _order(_frame(*rows)) == ["INC1", "INC2", "INC3"]
    assert _order(_frame(*rows[::-1])) == ["INC1", "INC2", "INC3"]


# ---------------------------------------------------------------- the other modes
def test_customer_dissatisfaction_mode_ranks_words_not_itsm_priority():
    df = _frame(_ticket("P1neg", 1, sentiment="negative", score=3),
                _ticket("P5hu", 5, sentiment="highly_unsatisfied", score=5),
                _ticket("P3none", 3, sentiment=Q.NO_FEEDBACK))
    assert _order(df, "Customer dissatisfaction") == ["P5hu", "P1neg", "P3none"]
    assert _order(df) == ["P1neg", "P3none", "P5hu"]           # follow-up order ignores the words


def test_itsm_priority_mode_ignores_open_state_before_priority():
    df = _frame(_ticket("C1", 1, open_=False), _ticket("O2", 2, over=50), _ticket("O1", 1, over=-1))
    assert _order(df, "ITSM priority (P1 first)") == ["O1", "C1", "O2"]


def test_date_modes_and_every_mode_is_deterministic():
    df = _frame(*(_ticket(n, p, open_=False, opened_days=d) for n, p, d in (("A", 3, 0), ("B", 3, 5), ("C", 1, 2))))
    assert _order(df, "Newest first") == ["B", "C", "A"] == _order(df, "Oldest first")[::-1]
    for mode in Q.SORT_MODES:
        assert _order(df, mode) == _order(df.sample(frac=1, random_state=1), mode)


@needs_demo
def test_sorting_never_changes_the_tickets_or_their_sentiment(demo):
    for mode in Q.SORT_MODES:
        out = Q.sort_tickets(demo, mode)
        assert sorted(out["number"]) == sorted(demo["number"])
        assert out.set_index("number")["sentiment"].equals(demo.set_index("number")["sentiment"].loc[out["number"]])


@needs_demo
def test_follow_up_order_on_demo_data(demo):
    out = Q.sort_tickets(demo)
    open_ = out[out["is_open"]]
    assert out.head(len(open_))["is_open"].all()                 # every open ticket before any closed one
    assert open_["priority_rank"].is_monotonic_increasing


# ---------------------------------------------------------------- grouping: text normalisation
@pytest.mark.parametrize("raw, expected", [
    ("Wi-Fi down", "wifi down"), ("WiFi down", "wifi down"), ("wi fi down", "wifi down"),
    ("Cannot log in", "cannot login"), ("Can't sign-in", "can t login"), ("E-mails stuck", "email stuck"),
    ("VPN keeps disconnecting", "vpn keeps disconnect"), ("Printer on floor 3", "printer on floor"),
])
def test_normalise_issue_text_merges_spelling_variants(raw, expected):
    assert Q.normalise_issue_text(raw, "") == f"{expected} {expected}"


# ---------------------------------------------------------------- grouping: demo data
@pytest.fixture(scope="module")
def grouped(demo):
    summary, labels = Q.recurring_issues(demo)
    return summary, labels, demo.assign(group=labels)


def _groups_of(g, *summaries):
    return [set(g.loc[g["short_description"] == s, "group"]) for s in summaries]


@needs_demo
def test_auto_grouping_is_deterministic_and_numbered_by_size(demo, grouped):
    summary, labels, _ = grouped
    again, labels2 = Q.recurring_issues(demo)
    assert labels.equals(labels2) and summary.equals(again)
    assert summary["cluster"].tolist() == list(range(1, len(summary) + 1))
    assert summary["tickets"].is_monotonic_decreasing and summary["tickets"].sum() == len(demo)
    assert summary.attrs["method"] == Q.GROUPING_METHOD and summary.attrs["groups"] == len(summary)
    assert 8 <= len(summary) <= 30


@needs_demo
def test_each_issue_summary_lands_in_exactly_one_group(grouped):
    _, _, g = grouped
    assert (g.groupby("short_description")["group"].nunique() == 1).all()


@needs_demo
@pytest.mark.parametrize("a, b", [
    ("Reports timing out", "Database queries very slow"),           # same problem, no shared words in the summary
    ("Cannot log in after password change", "Account locked out"),
    ("VPN keeps disconnecting", "Unable to stay connected to VPN"),
    ("Possible phishing email", "Clicked a suspicious link"),
    ("Mailbox full", "Cannot send emails - mailbox quota"),
    ("Request to install Excel", "Unable to install Tableau"),
])
def test_differently_worded_versions_of_one_issue_are_grouped(grouped, a, b):
    ga, gb = _groups_of(grouped[2], a, b)
    assert ga == gb


@needs_demo
@pytest.mark.parametrize("a, b", [
    ("Laptop extremely slow", "Database queries very slow"),          # shared word "slow", different problems
    ("Very slow office Wi-Fi", "Database queries very slow"),
    ("Laptop extremely slow", "Very slow office Wi-Fi"),
    ("Teams calls dropping", "VPN drops every few minutes"),          # shared word "drop"
    ("Unable to install Tableau", "VPN drops every few minutes"),      # some VPN descriptions mention Tableau
    ("Cannot log in after password change", "SAP login error"),       # shared word "login"
    ("Emails not arriving in Outlook", "Possible phishing email"),     # shared word "email"
])
def test_unrelated_issues_with_shared_words_are_kept_apart(grouped, a, b):
    ga, gb = _groups_of(grouped[2], a, b)
    assert ga.isdisjoint(gb)


@needs_demo
def test_representative_ticket_belongs_to_its_group(grouped):
    summary, _, g = grouped
    for _, row in summary.iterrows():
        member = g.loc[g["number"] == row["example_number"]]
        assert len(member) == 1 and member["group"].iat[0] == row["cluster"]
        assert member["short_description"].iat[0] == row["example"]
        assert row["top_terms"]


@needs_demo
@pytest.mark.parametrize("k", [6, 12, 20])
def test_fixed_group_count_is_respected(demo, k):
    summary, labels = Q.recurring_issues(demo, n_clusters=k)
    assert len(summary) == k == labels.nunique() and summary.attrs["threshold"] is None


# ---------------------------------------------------------------- grouping: small hand-written corpus
def test_small_corpus_groups_by_meaning_not_by_shared_words():
    texts = [
        ("Printer not printing", "The office printer shows offline."),
        ("Print jobs stuck in queue", "Documents wait in the printer queue."),
        ("Printer paper jam", "Paper jam error on the printer."),
        ("Printer offline", "Printer cannot be reached from my laptop."),
        ("Cannot log in", "Login fails after the password change."),
        ("Sign-in rejected", "Password not accepted at login."),
        ("Account locked after password reset", "Too many login attempts with the password."),
        ("Log in error", "The password is refused at sign in."),
        ("VPN keeps disconnecting", "The VPN connection drops every few minutes."),
        ("VPN drops", "VPN disconnects when on the VPN at home."),
        ("Unable to stay connected to VPN", "VPN tunnel drops repeatedly."),
        ("VPN disconnect", "The VPN drops and I must reconnect."),
    ]
    df = pd.DataFrame({"short_description": [a for a, _ in texts], "description": [b for _, b in texts]})
    df["number"] = [f"T{i:02d}" for i in range(len(df))]
    df = df.assign(has_feedback=True, category="X", is_dissatisfied=0.0, sentiment="neutral", reopen_count=0,
                   week=T0)
    # The automatic cut is designed for the app's 1,000 tickets (it allows at most n/5 groups), so a 12-ticket corpus
    # asks for its 3 groups explicitly; the test checks that the similarity tree itself separates the topics.
    summary, labels = Q.recurring_issues(df, n_clusters=3)
    assert labels.nunique() == 3
    for block in (slice(0, 4), slice(4, 8), slice(8, 12)):
        assert labels.iloc[block].nunique() == 1


def test_auto_grouping_on_tiny_input_still_returns_valid_groups():
    df = pd.DataFrame({"short_description": ["Printer jam", "Printer offline", "VPN drops", "VPN disconnect"],
                       "description": [""] * 4, "number": ["A", "B", "C", "D"]})
    df = df.assign(has_feedback=False, category="X", is_dissatisfied=float("nan"), sentiment=Q.NO_FEEDBACK,
                   reopen_count=0, week=T0)
    summary, labels = Q.recurring_issues(df)
    assert summary["tickets"].sum() == 4 and set(labels) == set(summary["cluster"])
    assert summary["dissatisfied_share"].isna().all()          # no feedback: no share, not 0%
