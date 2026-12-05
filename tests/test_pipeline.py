import pandas as pd
import pytest

from sentiment_agent.analytics import queries as Q
from sentiment_agent.db.database import Database
from sentiment_agent.pipeline.ingest import IngestionError, ingest_tickets, validate_tickets
from sentiment_agent.pipeline.score import score
from sentiment_agent.sentiment import SentimentEngine
from sentiment_agent.tickets.generator import generate_tickets, generate_to_csv


def test_generator_is_deterministic_and_well_formed():
    a = generate_tickets(200, 7, "2026-06-01", "2026-11-30")
    b = generate_tickets(200, 7, "2026-06-01", "2026-11-30")
    pd.testing.assert_frame_equal(a, b)
    assert len(a) == 200 and a["number"].is_unique
    assert set(a["data_origin"]) == {"synthetic_demo"}
    assert a["impact"].between(1, 3).all() and a["urgency"].between(1, 3).all()
    resolved = a.dropna(subset=["resolved_at"])
    assert (pd.to_datetime(resolved["resolved_at"]) >= pd.to_datetime(resolved["opened_at"])).all()


def test_validation_rejects_bad_rows():
    df = pd.DataFrame({"number": ["A", "A", "B", "C"], "opened_at": ["2026-01-01", "2026-01-01", "bad", "2026-01-02"],
                       "category": ["x"] * 4, "short_description": ["ok", "dup", "ok", " "]})
    out = validate_tickets(df)
    assert out["number"].tolist() == ["A"]
    with pytest.raises(IngestionError):
        validate_tickets(pd.DataFrame({"number": ["A"]}))


def test_end_to_end_ingest_score_analytics(tmp_settings, fake_backend):
    generate_to_csv(tmp_settings)
    assert ingest_tickets(tmp_settings)["ingested"] == 200
    eng = SentimentEngine(tmp_settings, backend=fake_backend)
    first = score(tmp_settings, target="tickets", engine=eng)
    assert first["scored"]["ticket"] > 200
    # idempotent: nothing left to score for the same model + rules
    assert score(tmp_settings, target="tickets", engine=eng)["scored"]["ticket"] == 0
    db = Database(tmp_settings.path("database"))
    df = Q.load_ticket_sentiment(db)
    assert len(df) == 200 and df["sentiment"].notna().all()
    assert set(df["sentiment"]) <= set(Q.SENTIMENT_ORDER) | {Q.NO_FEEDBACK}
    assert set(df.loc[df["has_feedback"], "sentiment"]) <= set(Q.SENTIMENT_ORDER)
    k = Q.kpis(df)
    assert 0 <= k["dissatisfied_share"] <= 1
    summary, labels = Q.recurring_issues(df, n_clusters=6)
    assert summary["tickets"].sum() == 200 and len(labels) == 200
    assert not Q.weekly_trend(df).empty
    # predictions table never holds human labels; annotations table stays empty
    assert db.query("SELECT COUNT(*) n FROM annotations")["n"].iat[0] == 0


def test_persistent_db_seed_refresh_and_keep(tmp_path):
    """Restart/redeploy semantics for a DB on a persistent disk."""
    from sentiment_agent.runtime import sync_seeded_db
    pkg, disk = tmp_path / "pkg.db", tmp_path / "disk" / "app.db"
    pkg.write_bytes(b"v1")
    assert sync_seeded_db(pkg, disk) == "seeded" and disk.read_bytes() == b"v1"
    assert sync_seeded_db(pkg, disk) == "unchanged"                 # restart, same image
    pkg.write_bytes(b"v2")                                           # redeploy with a new packaged DB
    assert sync_seeded_db(pkg, disk) == "refreshed" and disk.read_bytes() == b"v2"
    disk.write_bytes(b"v2+runtime-writes")                           # app wrote to its copy
    pkg.write_bytes(b"v3")
    assert sync_seeded_db(pkg, disk) == "kept_modified" and disk.read_bytes() == b"v2+runtime-writes"
    other = tmp_path / "other.db"; other.write_bytes(b"x")
    assert sync_seeded_db(pkg, other) == "kept_unknown"


def test_backend_choice_respects_memory_limit():
    from sentiment_agent.runtime import choose_backend
    assert choose_backend("transformer", None, 1024, libs_available=True) == ("transformer", None)
    assert choose_backend("transformer", 2048, 1024, libs_available=True) == ("transformer", None)
    b, note = choose_backend("transformer", 512, 1024, libs_available=True)
    assert b == "vader" and "512 MB" in note
    assert choose_backend("vader", 512, 1024) == ("vader", None)
    assert choose_backend("bert", None, 1024)[0] == "vader"


def test_backend_falls_back_when_transformer_libraries_are_missing():
    from sentiment_agent.runtime import choose_backend
    b, note = choose_backend("transformer", None, 1024, libs_available=False)
    assert b == "vader" and "transformer libraries" in note


def test_review_flag_end_to_end_keeps_the_model_category(tmp_settings, fake_backend):
    """A customer comment the model reads as neutral but that carries escalation + urgency signals is flagged for
    review after ingest + scoring, while its stored and displayed category stays neutral."""
    generate_to_csv(tmp_settings)
    ingest_tickets(tmp_settings)
    db = Database(tmp_settings.path("database"))
    with db.connect() as conn:
        number = conn.execute("SELECT number FROM tickets WHERE customer_comment IS NOT NULL LIMIT 1").fetchone()[0]
        conn.execute("UPDATE tickets SET customer_comment=? WHERE number=?",
                     ("This is my third complaint. Resolve ASAP.", number))
    score(tmp_settings, target="tickets", engine=SentimentEngine(tmp_settings, backend=fake_backend))
    df = Q.load_ticket_sentiment(db).set_index("number")
    row = df.loc[number]
    stored = db.query("SELECT category FROM latest_predictions WHERE item_id=? AND field='customer_comment'",
                      (number,))["category"].iat[0]
    assert stored == "neutral" and row["sentiment"] == "neutral"
    assert row["needs_review"] and {"escalation", "urgency"} <= set(row["review_signals"].split(","))
