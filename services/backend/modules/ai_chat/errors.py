"""What can go wrong with an answer, in words for the person asking.

A code for the page and a sentence for the reader. ``detail`` is what the
provider itself said, with anything that looks like a key taken out; it is for
the admin's Test button and the log, and a chat user never sees it.
"""

from __future__ import annotations

import re
from typing import Optional

MESSAGES = {
    "bad_key": "The AI provider refused the key. An administrator can check it in Settings.",
    "no_credit": "The AI provider says the account has no paid plan or no credit left, or has "
                 "reached its spending limit.",
    "forbidden": "The AI provider does not allow this account to use the model. It may need a paid plan.",
    "model_not_found": "The AI provider does not know this model. An administrator can pick another in Settings.",
    "no_tools": "This model cannot use tools, which the chat needs. An administrator can pick another in Settings.",
    "no_vision": "This AI model cannot read pictures. An administrator can choose one that can in Settings, AI chat.",
    "too_long": "The conversation is too long for this model. Start a new chat.",
    "rate_limited": "The AI provider is receiving too many requests. Wait a minute and try again.",
    "overloaded": "The AI provider is overloaded right now. Try again in a few minutes.",
    "provider_error": "The AI provider reported an error. Try again.",
    "bad_request": "The AI provider did not accept the request. An administrator can run the test in Settings.",
    "unreachable": "The AI provider cannot be reached.",
    "address_refused": "HoppyBrew does not connect to this address.",
    "timeout": "The AI provider took too long to answer.",
    "interrupted": "The connection to the AI provider was cut off before the answer was complete.",
    "bad_answer": "The AI provider sent something that could not be read.",
    "empty": "The AI gave no answer. Ask again, or an administrator can pick another model in Settings.",
    "too_large": "The answer was larger than HoppyBrew accepts, so it was cut off.",
    "refused": "The AI declined to answer this.",
    "cut_off": "The answer reached the longest length the model may write, so it stops here.",
    "too_many_steps": "The AI kept looking things up without answering. Ask for less at a time.",
    "off": "The AI chat is switched off.",
    "internal": "Something went wrong in HoppyBrew. Try again.",
}

_KEY_LIKE = re.compile(r"\b(?:sk|key|pk|rk)[-_][A-Za-z0-9*_\-.]{6,}", re.IGNORECASE)
_BEARER = re.compile(r"(?i)(bearer|x-api-key)[\s:=]+\S+")


def redact(text: object, *secrets: Optional[str]) -> str:
    """``text`` on one line, at most 300 characters, without keys."""
    clean = " ".join(str(text or "").split())
    for secret in secrets:
        if secret:
            clean = clean.replace(secret, "[key]")
    clean = _BEARER.sub(r"\1 [key]", clean)
    clean = _KEY_LIKE.sub("[key]", clean)
    return clean[:300]


class AIError(Exception):
    """An answer that failed. ``str()`` is safe to show and to log."""

    def __init__(self, code: str, detail: str = "", *, message: Optional[str] = None):
        self.code = code if code in MESSAGES else "provider_error"
        self.message = message or MESSAGES[self.code]
        self.detail = detail
        super().__init__(self.message)
