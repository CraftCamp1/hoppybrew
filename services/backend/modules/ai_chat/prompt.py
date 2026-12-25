"""What the model is told before every question.

The text, in ``system_prompt.txt``, is the same for every user and every
question, so a provider can keep it in its cache. Anything that changes (the
date, the open page, what became of earlier proposals) goes in front of the
question, in :func:`question`.

These are instructions, not a safeguard. A model can be talked out of them, by
its user or by a note in a recipe, so nothing here is what keeps data safe:
that is what the tools can and cannot do (``api/ai_tools.py``).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

SYSTEM = (Path(__file__).parent / "system_prompt.txt").read_text(encoding="utf-8")

# Also in the system prompt, but that is long, and Mistral has once answered an
# English question in German. Next to the question it is harder to overlook.
SAME_LANGUAGE = "Answer in the language of this message:"


def as_data(value: Any) -> str:
    """JSON that cannot close the ``<app_data>`` it stands in."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text.replace("<", "\\u003c")


def question(
    text: str, *, today: date, page: Optional[Dict[str, str]] = None,
    proposals: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """The user's words, after what the app knows. ``page`` is ``{kind, data}``."""
    parts = [f"Today is {today.isoformat()}."]
    if page:
        parts.append(f"The brewer has this {page['kind']} open: {as_data(page['data'])}")
    if proposals:
        parts.append(f"Your earlier proposals in this chat: {as_data(proposals)}")
    data = "\n".join(parts)
    return f"<app_data>\n{data}\n</app_data>\n\n{SAME_LANGUAGE}\n\n{text}"
