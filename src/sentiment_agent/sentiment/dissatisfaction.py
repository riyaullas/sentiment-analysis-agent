"""Transparent dissatisfaction-intensity signals.

"highly_unsatisfied" is NOT predicted by the model. It is a rule layer applied only to texts the
model already labels negative, and it reports *why* it fired. The rules are a hypothesis that the
human-labelled TWCS subset must confirm or reject (see evaluation/). Thresholds live in settings.yaml.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

PROFANITY = re.compile(r"\b(f+u+c+k\w*|wtf|shit\w*|crap\w*|bullshit|damn|hell|pissed|sucks?|suck(ed|ing)|"
                       r"bs|screw(ed)?\s+(you|me|up))\b", re.I)
ESCALATION = re.compile(r"\b(escalat\w*|manager|supervisor|complain(t|ing)?|lawyer|legal action|sue|refund|"
                        r"cancel(l?ing|led)?\s+(my|the|our)?\s*(account|service|subscription|contract)?|"
                        r"switch(ing)?\s+to|never\s+(again|use|buy|fly)|leaving|report(ing)? you|"
                        r"unacceptable|disgrace(ful)?|ridiculous|pathetic|useless|worst|terrible|horrible|"
                        r"awful|furious|outraged|fed up|sick of|joke)\b", re.I)
REPEATED = re.compile(r"\b(again|still\s+(not|no|waiting|broken|down|haven'?t)|(second|third|fourth|\d+(st|nd|rd|th))"
                      r"\s+time|for\s+(days|weeks|hours|months)|no\s+(one|body)\s+(has\s+)?(respond|repl|help|fix)\w*|"
                      r"keep(s)?\s+(happening|failing|dropping|crashing)|every\s+(day|time)|yet\s+again|"
                      r"been\s+waiting|(\d+|several|multiple|many)\s+(calls|emails|tickets|times|days|weeks))\b",
                      re.I)
URGENCY = re.compile(r"\b(asap|urgent(ly)?|immediately|right now|critical|emergency|losing (money|business|"
                     r"customers)|can'?t work|cannot work|business (is )?down|production (is )?down)\b", re.I)


@dataclass(frozen=True)
class DissatisfactionSignals:
    strong_negative: bool
    profanity: bool
    escalation: bool
    repeated_contact: bool
    urgency: bool
    shouting: bool
    exclamations: bool

    @property
    def reasons(self) -> list[str]:
        return [name for name, on in self.__dict__.items() if on]

    @property
    def count(self) -> int:
        return len(self.reasons)


def _shouting(text: str) -> bool:
    words = [w for w in re.findall(r"[A-Za-z]{3,}", text)]
    if len(words) < 3:
        return False
    caps = sum(1 for w in words if w.isupper())
    return caps >= 3 and caps / len(words) >= 0.4


def detect_signals(text: str, p_negative: float, strong_negative_prob: float = 0.85) -> DissatisfactionSignals:
    t = text or ""
    return DissatisfactionSignals(
        strong_negative=p_negative >= strong_negative_prob,
        profanity=bool(PROFANITY.search(t)),
        escalation=bool(ESCALATION.search(t)),
        repeated_contact=bool(REPEATED.search(t)),
        urgency=bool(URGENCY.search(t)),
        shouting=_shouting(t),
        exclamations=t.count("!") >= 3 or "?!" in t or "!?" in t,
    )


# ---------------------------------------------------------------- intensity rules v1.2 (decide highly_unsatisfied)
# v1.1 escalated any model-negative text with 2 of the 7 signals above. Development data (400 TWCS tweets disjoint
# from the evaluation batch, AI-reference labels; see docs/MODEL_IMPROVEMENT.md) showed that most false escalations
# were ordinary complaints where strong_negative met ONE weak cue: an "again"/"still", a single harsh word such as
# "worst", or exclamation marks. v1.2 separates the cues:
#   decisive  - any ONE escalates: strong profanity, shouting (capitals or a run of angry emoji), a threat to leave,
#               escalate or take action, or explicitly intense wording ("extremely disappointed")
#   supporting - escalate only when at least `min_supporting_signals` (3) occur together: very likely negative
#               (model), harsh evaluation words, repeated-contact evidence, exclamation runs, mild profanity
# The rule still applies only to texts the model labels negative.
STRONG_PROFANITY = re.compile(r"\b(f+u+c+k\w*|fck\w*|shit\w*|bullshit|piss(ed)?|ass(holes?)?|cunts?|bs)\b", re.I)
MILD_PROFANITY = re.compile(r"\b(sucks?|suck(ed|ing)|crap\w*|damn\w*|hell|wth|wtf|tf|screw(ed)?\s+(you|me|up)|trash|"
                            r"garbage)\b", re.I)
THREAT = re.compile(
    r"\b(lawyer|legal action|sue|suing|court|ombudsman|boycott|escalat\w*|supervisor|manager|team lead|"
    r"formal complaint|"
    r"cancel(l?ing|led)?\s+(my|the|our)\s+(account|service|subscription|contract|membership|order)|"
    r"switch(ing)?\s+(to|providers?|banks?|carriers?)|moving\s+(to|out of)|"
    r"never\s+(again|use|using|buy|buying|fly|flying|shop|order)|"
    r"(los(e|ing)|lost)\s+(a\s+)?(loyal\s+)?customers?|done\s+with\s+(you|this|them)|so\s+done|"
    r"(won'?t|will\s+not|not)\s+be\s+(back|returning|using)|find\s+a\s+new|stop\s+(flying|using)|uninstall\w*|"
    r"(don'?t|do\s+not|never)\s+(travel|fly|bank|shop|buy|use|order)\s+(with|from|at)?|"
    r"consider(ing)?\s+(switching|leaving|moving|cancell?ing|buying\s+an?\s+\w+)|time\s+to\s+(switch|leave|find))\b",
    re.I)
INTENSE = re.compile(r"\b(extremely|so|very|absolutely|highly|completely|utterly|totally|really|beyond)\s+"
                     r"(disappointed|dissatisfied|unhappy|angry|upset|frustrated|annoyed|disgusted|furious|rude|"
                     r"terrible|horrible|awful|unacceptable|pathetic|worst|done)\b", re.I)
HARSH = re.compile(r"\b(worst|terrible|horrible|awful|disgust\w*|disgrace\w*|pathetic|useless|unacceptable|"
                   r"ridiculous|appall\w*|outrage\w*|furious|joke|incompetent|scam\w*|thie(f|ves)|liars?|lying|lied|"
                   r"rude|shocking|abysmal|fed up|sick of)\b", re.I)
REPEATED_STRICT = re.compile(
    r"\b((second|third|fourth|fifth|\d+(st|nd|rd|th))\s+time|"
    r"(\d+|several|multiple|many|numerous)\s+(calls|emails|tickets|times|messages|attempts)|"
    r"for\s+(days|weeks|months)|(\d+|two|three|four|several)\s+(days|weeks|months)|"
    r"no\s*(one|body)\s+(has\s+)?(respond|repl|help|call|got back)\w*|yet\s+again|once\s+again|"
    r"still\s+(no|not|waiting|haven'?t|hasn'?t))\b", re.I)
ANGRY_EMOJI = re.compile("[\U0001F620\U0001F621\U0001F624\U0001F92C]")
DECISIVE = ("profanity", "shouting", "threat_or_escalation", "intense_language")
SUPPORTING = ("strong_negative", "harsh_words", "repeated_contact", "exclamations", "mild_profanity")


@dataclass(frozen=True)
class IntensityAssessment:
    decisive: tuple[str, ...]
    supporting: tuple[str, ...]
    min_supporting: int = 3

    @property
    def reasons(self) -> list[str]:
        return [*self.decisive, *self.supporting]

    @property
    def escalate(self) -> bool:
        return bool(self.decisive) or len(self.supporting) >= self.min_supporting


def assess_intensity(text: str, p_negative: float, strong_negative_prob: float = 0.85,
                     min_supporting: int = 3) -> IntensityAssessment:
    """Rules v1.2: which decisive and supporting intensity cues a (model-negative) text carries."""
    t = text or ""
    found = {
        "profanity": bool(STRONG_PROFANITY.search(t)),
        "shouting": _shouting(t) or len(ANGRY_EMOJI.findall(t)) >= 2,
        "threat_or_escalation": bool(THREAT.search(t)),
        "intense_language": bool(INTENSE.search(t)),
        "strong_negative": p_negative >= strong_negative_prob,
        "harsh_words": bool(HARSH.search(t)),
        "repeated_contact": bool(REPEATED_STRICT.search(t)),
        "exclamations": t.count("!") >= 3 or "?!" in t or "!?" in t,
        "mild_profanity": bool(MILD_PROFANITY.search(t)),
    }
    return IntensityAssessment(tuple(s for s in DECISIVE if found[s]), tuple(s for s in SUPPORTING if found[s]),
                               min_supporting)


# ---------------------------------------------------------------- review flag (display only; never changes a category)
# Needs review deliberately keeps the v1 signal set above (detect_signals) and its own threshold: it is a prompt for
# a human when a NON-negative label meets dissatisfaction wording, and is unchanged by the v1.2 category rules.
MODEL_SIGNALS = ("strong_negative",)   # derived from the model's probability, not from the text


def rule_signals(text: str) -> list[str]:
    """The text-based signals only (everything except strong_negative), checked on ANY text.

    The engine applies the rule layer only to model-negative texts (rules v1.1). This helper lets the app show
    when the text itself carries dissatisfaction signals that the model's label does not reflect."""
    return [r for r in detect_signals(text, 0.0).reasons if r not in MODEL_SIGNALS]


def needs_review(model_label: str, text: str, min_signals: int = 2) -> list[str]:
    """Signals that disagree with a non-negative model label: returned when the model did NOT say negative but
    at least `min_signals` text signals fired (the same threshold the rules use to escalate). Empty otherwise.
    A review flag is a prompt for a human, not a prediction; it is not validated against human labels."""
    if model_label == "negative":
        return []
    found = rule_signals(text)
    return found if len(found) >= min_signals else []
