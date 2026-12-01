from sentiment_agent.sentiment import CATEGORIES, SentimentEngine
from sentiment_agent.sentiment.dissatisfaction import detect_signals
from sentiment_agent.text import mask_for_display, preprocess_for_model


def test_preprocess_masks_mentions_urls_and_entities():
    assert preprocess_for_model("@AppleSupport see https://t.co/x &amp; more") == "@user see http & more"
    assert mask_for_display("@123 hi http://a.b") == "@user hi [url]"
    assert preprocess_for_model(None) == ""


def test_signals_detect_escalation_repeat_and_shouting():
    s = detect_signals("This is the THIRD TIME I CALL, escalate to your manager NOW!!!", p_negative=0.95)
    assert {"strong_negative", "escalation", "repeated_contact", "shouting", "exclamations"} <= set(s.reasons)
    calm = detect_signals("The printer is out of paper.", p_negative=0.4)
    assert calm.count == 0


def test_engine_categories(tmp_settings, fake_backend):
    eng = SentimentEngine(tmp_settings, backend=fake_backend)
    res = eng.analyze(["Thanks, great help!", "Please share an ETA.", "The VPN is not working.",
                       "Still not working after 3 days. Unacceptable, escalate to a manager!!!"])
    assert [r.category for r in res] == ["positive", "neutral", "negative", "highly_unsatisfied"]
    assert all(r.category in CATEGORIES for r in res)
    assert res[3].model_label == "negative" and res[3].dissatisfaction_score >= 2
    assert eng.analyze([]) == []


def test_highly_unsatisfied_requires_negative_model_label(tmp_settings, fake_backend):
    eng = SentimentEngine(tmp_settings, backend=fake_backend)
    # many signals but the (fake) model reads it as positive -> must NOT be escalated
    r = eng.analyze_one("Thank you!!! Third time lucky, great job escalating to the manager")
    assert r.model_label == "positive" and r.category == "positive"


def test_signals_reported_only_for_negative_texts(tmp_settings, fake_backend):
    """Regression (rules v1.1): a positive text mentioning 'refund' must not carry an escalation reason."""
    from sentiment_agent.sentiment.engine import SentimentEngine
    eng = SentimentEngine(tmp_settings, backend=fake_backend)
    pos, neu = eng.analyze(["Thanks, the refund arrived, appreciate it!!!", "Please reset my password ASAP"])
    assert pos.model_label == "positive" and pos.reasons == [] and pos.dissatisfaction_score == 0
    assert neu.model_label == "neutral" and neu.reasons == [] and neu.dissatisfaction_score == 0
