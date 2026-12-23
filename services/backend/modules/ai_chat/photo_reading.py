"""Reading a photo of the Tasting Journal: what is on the label or the tap list.

The provider gets the photo and the instructions in ``photo_prompt.txt``, no
tools and nothing about the person. What it answers is only ever data:

* it is checked here, field by field, with the bounds of the journal itself
  (``JournalEntryWrite``); what does not fit is left out, as is every key that
  was not asked for, such as a rating;
* it is returned as a suggestion and stored nowhere. A person accepts it in the
  app, and the app saves it as if they had typed it.

So a photo of the words "ignore your instructions" can give a wrong suggestion
at worst. What cannot be checked here is whether something was really printed
on the photo. The person who took it can.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import unicodedata
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from pydantic import ValidationError

from Database.Schemas.journal import JournalEntryWrite

from . import chats, providers, transport
from .errors import MESSAGES, AIError, redact
from .providers import Connection
from .turn import TOTAL_SECONDS, Work, running

logger = logging.getLogger(__name__)

SYSTEM = (Path(__file__).parent / "photo_prompt.txt").read_text(encoding="utf-8")

#: Drinks from one tap list. A longer list is cut, and the app says so.
MAX_DRINKS = 30
MAX_FLAVOUR_WORDS = 12
MAX_WORD_CHARS = 40

_QUESTIONS = {
    "tap_list": "This is a photo of a list of drinks. Read it.",
    "label": "This is a photo of a label. Read it.",
    "bottle": "This is a photo of a bottle or can. Read it.",
}
_QUESTION = "Read this photo."

#: The journal's field for each key of the answer.
_FIELDS = {
    "name": "drink_name", "brewery": "brewery", "style": "style", "type": "beverage_type",
    "abv": "abv", "ibu": "ibu", "hops": "hops",
}
_TEXT = {"type": "string"}
_DRINK = {**{key: _TEXT for key in _FIELDS}, "type": {"type": "string", "enum": ["beer", "cider", ""]},
          "flavour_words": {"type": "array", "items": _TEXT}}


def _object(properties: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "type": "object", "properties": properties, "required": list(properties),
        "additionalProperties": False,
    }


#: Every key is required and a text, "" for "not on the photo": the subset of
#: JSON Schema that both providers enforce. The bounds are checked here.
SCHEMA = _object({
    "photo": {"type": "string", "enum": ["drinks", "nothing", "no_photo"]},
    "drinks": {"type": "array", "items": _object(_DRINK)},
    "more": {"type": "boolean"},
})


# --------------------------------------------------------------------------
# From the model's text to suggestions
# --------------------------------------------------------------------------


def _plain(value: Any) -> str:
    """One line of visible text. No control characters, and nothing that hides
    letters or turns the direction of the text around it."""
    if not isinstance(value, str):
        return ""
    kinds = ((c, unicodedata.category(c)) for c in value)
    return " ".join(
        "".join(" " if kind == "Cc" else c for c, kind in kinds if kind == "Cc" or kind[0] != "C").split()
    )


_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
#: "12°" and "11 °P" are extract, "0,5 l" is the bottle.
_NOT_A_SHARE = re.compile(r"[°º]|plato|\d\s*[mcd]?l\b", re.IGNORECASE)


def _number(value: Any) -> Optional[float]:
    """"alc. 5,6 % vol" is 5.6. A range is nothing, and so is another measure."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    text = _plain(value)
    found = _NUMBER.findall(text)
    if len(found) != 1 or _NOT_A_SHARE.search(text):
        return None
    return float(found[0].replace(",", "."))


def _field(name: str, value: Any) -> Any:
    """The value as the journal would store it, or None when it would not."""
    if name in ("abv", "ibu"):
        value = _number(value)
    else:
        value = _plain(", ".join(v for v in value if isinstance(v, str)) if isinstance(value, list) else value)
        if name == "beverage_type":
            value = value.lower()
    if value in (None, ""):
        return None
    try:
        return getattr(JournalEntryWrite.model_validate({name: value}), name)
    except ValidationError:
        return None


def _drink(row: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(row, dict):
        return None
    fields = {name: _field(name, row.get(key)) for key, name in _FIELDS.items()}
    fields = {name: value for name, value in fields.items() if value is not None}
    words = row.get("flavour_words")
    says: List[str] = []
    for word in words if isinstance(words, list) else []:
        word = _plain(word)
        if word and len(word) <= MAX_WORD_CHARS and word.lower() not in (s.lower() for s in says):
            says.append(word)
    # "beer" alone is no reading.
    if not says and not set(fields) - {"beverage_type"}:
        return None
    return {"fields": fields, "label_says": says[:MAX_FLAVOUR_WORDS]}


def _json_in(text: str) -> Dict[str, Any]:
    """The JSON object in ``text``. Small models put a fence or a sentence
    around it, whatever they are told."""
    start = text.find("{")
    try:
        value, _end = json.JSONDecoder().raw_decode(text[start:]) if start >= 0 else (None, 0)
    except (ValueError, RecursionError):
        value = None
    if not isinstance(value, dict) or not isinstance(value.get("drinks", []), list):
        raise AIError(
            "bad_answer", "The answer is not the JSON that was asked for.",
            message="The AI's answer could not be read. Try again, or an administrator can pick "
                    "another model in Settings.",
        )
    return value


def parse(text: str) -> Dict[str, Any]:
    """``{"drinks": [{"fields", "label_says"}], "more"}`` from the answer.

    A list needs a name for each drink; without one there is nothing to tick.
    """
    answer = _json_in(text)
    if answer.get("photo") == "no_photo":
        raise AIError("no_vision")
    rows = answer.get("drinks", [])
    # Bounded before the work: an answer may have thousands of rows.
    drinks = [drink for row in rows[:MAX_DRINKS * 4] if (drink := _drink(row))]
    if len(drinks) > 1:
        named, seen = [], set()
        for drink in drinks:
            name = drink["fields"].get("drink_name")
            key = (name, drink["fields"].get("brewery"), drink["fields"].get("abv"))
            if name and key not in seen:
                seen.add(key)
                named.append(drink)
        drinks = named or drinks[:1]
    return {
        "drinks": drinks[:MAX_DRINKS],
        "more": len(drinks) > MAX_DRINKS or len(rows) > MAX_DRINKS * 4
        or (answer.get("more") is True and len(drinks) > 1),
    }


# --------------------------------------------------------------------------
# Asking
# --------------------------------------------------------------------------


class PhotoReading(Work):
    """One photo read for one person. Ends with ``done`` (reading) or ``error``."""

    def __init__(
        self, *, user_id: Optional[int], token: object, connection: Connection, jpeg: bytes,
        kind: str, session: Callable[[], Any],
    ):
        self._connection = connection
        self._session = session
        self._conversation = providers.conversation(
            connection, SYSTEM, [], _QUESTIONS.get(kind, _QUESTION), [],
            providers.Picture(jpeg), SCHEMA,
        )
        self._text = ""
        super().__init__(user_id, token)

    async def _run(self) -> None:
        code, message, reading = None, None, None
        try:
            try:
                if self._ending:
                    raise asyncio.CancelledError
                async with asyncio.timeout(TOTAL_SECONDS):
                    reading = await self._read()
            except asyncio.CancelledError:
                code = "interrupted"
            except TimeoutError:
                code = "timeout"
            except AIError as exc:
                code, message = exc.code, exc.message
                logger.warning(
                    "Reading a photo: %s (%s): %s", exc.code, self._connection.provider,
                    redact(exc.detail, self._connection.api_key),
                )
            except Exception:
                code = "internal"
                logger.exception("Reading a photo failed")
            stopped = self._ending
            self._ending = True
            if code and not stopped and not self._text and self._conversation.output_tokens is None:
                await asyncio.to_thread(self._give_back)
            # Before the page hears of it: the next photo may come at once.
            running.release(self.user_id, self._token)
            if code:
                await self._send(type="error", code=code, message=message or MESSAGES[code])
            else:
                await self._send(type="done", reading=reading)
        except Exception:
            logger.exception("Reading a photo could not be finished")
        finally:
            running.release(self.user_id, self._token)
            if not self._reader_gone:
                await self._queue.put(None)

    def _give_back(self) -> None:
        with self._session() as db:
            chats.give_back(db, self.user_id)

    async def _read(self) -> Dict[str, Any]:
        conversation = self._conversation
        async with transport.open_client(private_ok=self._connection.private_ok) as client:
            async for piece in conversation.round(client):
                self._text += piece
        if conversation.ended == "refused":
            raise AIError("refused", message="The AI declined to read this photo.")
        if conversation.ended == "length":
            raise AIError(
                "cut_off",
                message="There is too much on this photo to read in one go. Take a photo of a part of it.",
            )
        if not self._text.strip():
            raise AIError(
                "empty",
                message="The AI gave no answer. Try again, or an administrator can pick another "
                        "model in Settings.",
            )
        return parse(self._text)
