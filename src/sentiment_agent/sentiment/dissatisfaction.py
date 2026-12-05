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


# ---------------------------------------------------------------- review flag (display only; never changes a category)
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
