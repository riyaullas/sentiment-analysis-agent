"""Phase 8: intensity rules v1.2 and the non-English caveat. Artificial texts only; the fake backend reads
complaint words as negative with p(negative) = 0.9, so `strong_negative` is always one supporting cue here."""
import pytest

from sentiment_agent.sentiment import SentimentEngine
from sentiment_agent.sentiment.dissatisfaction import assess_intensity, detect_signals, needs_review
from sentiment_agent.sentiment.engine import RULE_VERSION
from sentiment_agent.sentiment.language import likely_non_english


@pytest.fixture
def eng(tmp_settings, fake_backend):
    return SentimentEngine(tmp_settings, backend=fake_backend)


# ---------------------------------------------------------------- ordinary complaints stay negative
@pytest.mark.parametrize("text", [
    "The VPN is not working again.",                 # 'again' alone is no longer evidence of repeated contact
    "This is the worst update.",                     # one harsh word + model negativity: escalated by v1.1
    "Delivery failed!!!",                            # exclamation marks + model negativity: escalated by v1.1
    "Still not working, really not great.",          # repeated contact + model negativity: 2 supporting cues
])
def test_ordinary_complaints_are_negative_not_highly_unsatisfied(eng, text):
    r = eng.analyze_one(text)
    assert r.model_label == "negative" and r.category == "negative", (text, r.reasons)


def test_v11_would_have_escalated_two_of_these():
    """Documents the change: the v1 signal count reached 2 on these texts."""
    for text in ("This is the worst update.", "Delivery failed!!!"):
        assert detect_signals(text, 0.9).count >= 2
        assert not assess_intensity(text, 0.9).escalate


# ---------------------------------------------------------------- severe dissatisfaction is still escalated
@pytest.mark.parametrize("text, cue", [
    ("Not working. I'm switching to another provider.", "threat_or_escalation"),
    ("Still broken, escalate this to your manager.", "threat_or_escalation"),
    ("Still not working, I will never use this service again.", "threat_or_escalation"),
    ("I am extremely disappointed, the app is broken.", "intense_language"),
    ("THIS IS NOT WORKING AND NOBODY CARES", "shouting"),
    ("This is not working 😡😡", "shouting"),
    ("this shit is still not working", "profanity"),
])
def test_one_decisive_cue_escalates(eng, text, cue):
    r = eng.analyze_one(text)
    assert r.category == "highly_unsatisfied" and cue in r.reasons, (text, r.reasons)


def test_three_supporting_cues_escalate_two_do_not(eng):
    three = eng.analyze_one("Ridiculous, still not working after 3 days")      # strong_neg, harsh, repeated
    assert three.category == "highly_unsatisfied"
    assert set(three.reasons) == {"strong_negative", "harsh_words", "repeated_contact"}
    two = eng.analyze_one("Ridiculous, it is not working")                       # strong_neg, harsh
    assert two.category == "negative" and two.dissatisfaction_score == 2


def test_mild_profanity_is_supporting_only(eng):
    assert eng.analyze_one("The app sucks, not working").category == "negative"
    assert eng.analyze_one("The app sucks, still not working!!!").category == "highly_unsatisfied"


def test_rules_never_apply_to_non_negative_labels(eng):
    r = eng.analyze_one("Thank you!!! I was going to switch to another provider, great help from your manager")
    assert r.model_label == "positive" and r.category == "positive" and r.reasons == []


# ---------------------------------------------------------------- known limitation: sarcasm
def test_sarcastic_positive_keeps_the_model_label(eng):
    """Not fixed in v1.2 (too little development evidence): a sarcastic 'thanks' read as positive stays positive.
    The category is never changed by text rules outside the negative class."""
    r = eng.analyze_one("Thanks for cancelling my flight, great job")
    assert r.category == "positive" and r.reasons == []


# ---------------------------------------------------------------- neutral technical reports
@pytest.mark.parametrize("text", ["How do I reset my password?", "The printer shows error code 50.",
                                  "Is there an outage in my area?"])
def test_neutral_technical_reports_stay_neutral(eng, text):
    r = eng.analyze_one(text)
    assert r.category == "neutral" and r.reasons == []


# ---------------------------------------------------------------- non-English caveat
@pytest.mark.parametrize("text, expected", [
    ("アマゾンで注文した商品が届かない", True),
    ("@user hola, necesito ayuda con mi cuenta por favor, no puedo entrar", True),
    ("@user zwei Tage in Folge nicht geliefert, das ist ein Witz und ich bin sauer", True),
    ("@user my order has not arrived and I need help with my account", False),
    ("@user the cafe at the station is great, gracias amigos", False),     # one foreign word in English text
    ("👍🏻👍🏻", False), ("", False), (None, False),
])
def test_likely_non_english(text, expected):
    assert likely_non_english(text) is expected


def test_non_english_is_a_caveat_not_a_category(eng):
    r = eng.analyze_one("アマゾンで注文した商品が届かない")
    assert r.non_english is True and r.category in ("positive", "neutral", "negative", "highly_unsatisfied")
    assert eng.analyze_one("The VPN is not working again.").non_english is False


# ---------------------------------------------------------------- Needs review is separate and unchanged
def test_needs_review_is_independent_of_the_category_rules(eng):
    s1 = "This is my third complaint. Resolve ASAP."
    assert set(needs_review("positive", s1)) >= {"escalation", "urgency"}       # same v1 signals as before
    assert needs_review("negative", s1) == []
    r = eng.analyze_one("Thank you!!! Third time lucky, great job escalating to the manager")
    assert r.category == "positive" and needs_review(r.model_label, r.text)    # flag shown beside, label kept


def test_rule_version_recorded():
    assert RULE_VERSION == "dissatisfaction-rules-v1.2"
