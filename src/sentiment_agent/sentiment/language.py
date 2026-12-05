"""Lightweight "probably not English" check (no dependency, no model).

The sentiment model is English-only. TWCS contains Japanese, Spanish, Portuguese, German, French and other tweets
(about 3% of the research sample), which the model mostly labels neutral with high confidence. This check only
FLAGS such texts so the app can say the label is unreliable; it never changes a sentiment category.

Rule: a text is flagged when at least 30% of its letters are outside the Latin script (CJK, Thai, Devanagari,
Cyrillic...), or when Latin-script function words of Spanish, Portuguese, German, French or Italian outnumber
English ones (at least two such words). Mentions, links and hashtags are ignored. Short texts are never flagged.
"""
from __future__ import annotations

import re

_EN = frozenset("the a an and or but to of in on at for with my your you i is are was be it this that not no have "
                "has do does can can't cant just me we our they what why how when where please thanks".split())
_OTHER = frozenset((
    "el la los las de que y en por para con una un es no mi su lo se del al muy gracias hola pero "   # es
    "o os as do da dos das em um uma não com meu minha para obrigado obrigada você "               # pt
    "der die das und ist ich nicht ein eine mit auf für zu den dem sie wir es auch "               # de
    "le les des et est je pas un une du au avec pour sur mais vous nous "                           # fr
    "il di che è per non una sono ho mi").split()) - _EN                                            # it
_STRIP = re.compile(r"@\w+|\[url\]|https?://\S+|#\w+")
_WORD = re.compile(r"[^\W\d_]+", re.U)


def likely_non_english(text: str | None) -> bool:
    t = _STRIP.sub(" ", text or "")
    letters = [c for c in t if c.isalpha()]
    if len(letters) < 3:
        return False
    if sum(1 for c in letters if ord(c) > 0x024F) / len(letters) >= 0.3:
        return True
    words = [w.lower() for w in _WORD.findall(t)]
    english = sum(w in _EN for w in words)
    other = sum(w in _OTHER for w in words)
    return other >= 2 and other > english
