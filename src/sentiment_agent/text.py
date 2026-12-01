"""Text normalisation shared by every sentiment backend.

The cardiffnlp Twitter models were trained with user mentions replaced by '@user' and
URLs by 'http'; we apply the same preprocessing so inputs match the training distribution.
"""
from __future__ import annotations

import html
import re

_MENTION = re.compile(r"@\w+")
_URL = re.compile(r"https?://\S+|www\.\S+")
_WS = re.compile(r"\s+")


def preprocess_for_model(text: str | None) -> str:
    """Mask mentions/URLs, unescape HTML entities, collapse whitespace."""
    if text is None:
        return ""
    t = html.unescape(str(text))
    t = _URL.sub("http", t)
    t = _MENTION.sub("@user", t)
    return _WS.sub(" ", t).strip()


def mask_for_display(text: str | None) -> str:
    """Privacy masking for anything shown in reports/dashboards (handles + URLs)."""
    if text is None:
        return ""
    t = html.unescape(str(text))
    t = _URL.sub("[url]", t)
    t = _MENTION.sub("@user", t)
    return _WS.sub(" ", t).strip()
