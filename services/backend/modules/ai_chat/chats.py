"""Chats on this server: who asked what, what came back, and how often.

Every read and write here is through a query on ``user_id``. A chat that is
somebody else's does not exist: the same :class:`ChatNotFound` as a number that
was never used.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import Database.Models as models
from Database.timestamps import utc_now

from . import proposals
from .errors import MESSAGES
from .providers import Past

MAX_QUESTION_CHARS = 4000
#: How much of a chat goes along with a new question.
MAX_PAST_MESSAGES = 20
MAX_PAST_CHARS = 24_000
#: A chat is closed for new questions after this many messages.
MAX_CHAT_MESSAGES = 100
TITLE_CHARS = 60


class ChatNotFound(Exception):
    def __init__(self):
        super().__init__("Chat not found")


class ChatFull(Exception):
    def __init__(self):
        super().__init__("This chat has become too long. Start a new one.")


class DailyLimitReached(Exception):
    def __init__(self, limit: int):
        super().__init__(
            f"You have used up today's questions. The limit on this server is {limit} a day. "
            "It starts again at midnight UTC."
        )


@dataclass
class Asked:
    chat_id: int
    title: str
    message_id: int
    past: List[Past]


def today() -> date:
    return utc_now().date()


# -- the daily limit --------------------------------------------------------


def _usage(db: Session, user_id: Optional[int]):
    return db.query(models.AIUsage).filter(
        models.AIUsage.user_id == user_id, models.AIUsage.day == today()
    )


def used_today(db: Session, user_id: Optional[int]) -> int:
    row = _usage(db, user_id).first()
    return row.messages if row else 0


def _count_one(db: Session, user_id: Optional[int], limit: int) -> None:
    """One more question today, unless that is over the limit.

    A single UPDATE with the limit in its WHERE: two questions at the same
    moment cannot both be the last one.
    """
    if _usage(db, user_id).first() is None:
        try:
            with db.begin_nested():
                db.add(models.AIUsage(user_id=user_id, day=today(), messages=0))
        except IntegrityError:
            pass  # the other request made the row
    counted = _usage(db, user_id).filter(models.AIUsage.messages < limit).update(
        {models.AIUsage.messages: models.AIUsage.messages + 1}, synchronize_session=False
    )
    if not counted:
        raise DailyLimitReached(limit)


def count_one(db: Session, user_id: Optional[int], limit: int) -> None:
    """For what is asked outside a chat: reading a photo."""
    _count_one(db, user_id, limit)
    db.commit()


def give_back(db: Session, user_id: Optional[int]) -> None:
    """The provider failed before it said anything: that question is free."""
    _usage(db, user_id).filter(models.AIUsage.messages > 0).update(
        {models.AIUsage.messages: models.AIUsage.messages - 1}, synchronize_session=False
    )
    db.commit()


# -- asking and answering ---------------------------------------------------


def _own(db: Session, chat_id: int, user_id: Optional[int]) -> "models.AIChat":
    chat = (
        db.query(models.AIChat)
        .filter(models.AIChat.id == chat_id, models.AIChat.user_id == user_id)
        .first()
    )
    if chat is None:
        raise ChatNotFound()
    return chat


def _title(text: str) -> str:
    line = " ".join(text.split())
    if len(line) <= TITLE_CHARS:
        return line
    return line[:TITLE_CHARS].rsplit(" ", 1)[0].rstrip(" ,.;:") + "..."


def _past(messages: List["models.AIMessage"]) -> List[Past]:
    """The latest questions that were answered, with their answers, as text."""
    pairs = []
    for question, answer in zip(messages, messages[1:]):
        if question.role == "user" and answer.role == "assistant" and answer.text.strip():
            pairs.append((question.text, answer.text))
    kept: List[Past] = []
    size = 0
    for question, answer in reversed(pairs[-(MAX_PAST_MESSAGES // 2):]):
        size += len(question) + len(answer)
        if size > MAX_PAST_CHARS:
            break
        kept[:0] = [Past("user", question), Past("assistant", answer)]
    return kept


def ask(
    db: Session, user_id: Optional[int], chat_id: Optional[int], text: str,
    context: Optional[Dict[str, Any]], limit: int,
) -> Asked:
    """Store the question and count it, in one transaction."""
    chat = _own(db, chat_id, user_id) if chat_id is not None else None
    earlier = list(chat.messages) if chat else []
    if len(earlier) >= MAX_CHAT_MESSAGES:
        raise ChatFull()
    _count_one(db, user_id, limit)
    if chat is None:
        chat = models.AIChat(user_id=user_id, title=_title(text))
        db.add(chat)
        db.flush()
    chat.updated_at = utc_now()
    message = models.AIMessage(chat_id=chat.id, role="user", text=text, context=context)
    db.add(message)
    db.commit()
    return Asked(chat.id, chat.title, message.id, _past(earlier))


def _what(row: "models.AIProposal") -> Dict[str, Any]:
    if row.kind == "batch":
        return {"for": f"the profiles of batch {row.batch_id}", "changes": row.summary.get("changes")}
    return {
        "for": f"a change to recipe {row.recipe_id}" if row.kind == "change" else "a new recipe",
        "figures": row.summary.get("figures", {}).get("after"),
        "ingredients": row.summary.get("ingredients"),
    }


def proposal_notes(db: Session, chat_id: int, user_id: Optional[int]) -> List[Dict[str, Any]]:
    """What became of the chat's last proposals, for the model."""
    _own(db, chat_id, user_id)
    rows = (
        db.query(models.AIProposal)
        .filter(
            models.AIProposal.chat_id == chat_id,
            models.AIProposal.message_id.is_not(None),
            models.AIProposal.status != "replaced",
        )
        .order_by(models.AIProposal.id.desc())
        .limit(3)
        .all()
    )
    words = {"open": "not decided yet", "accepted": "saved by the user", "dismissed": "dismissed"}
    return [
        {
            "name": row.summary.get("name"),
            **_what(row),
            "status": words[row.status],
            **({"saved_as_recipe_id": row.saved_recipe_id} if row.saved_recipe_id else {}),
        }
        for row in reversed(rows)
    ]


def answer(
    db: Session, chat_id: int, proposal_ids: List[int], **values: Any
) -> Optional[Dict[str, Any]]:
    """Store an answer, whole or in part. None when the chat was deleted."""
    if db.get(models.AIChat, chat_id) is None:
        return None
    message = models.AIMessage(chat_id=chat_id, role="assistant", **values)
    db.add(message)
    try:
        db.flush()
        if proposal_ids:
            db.query(models.AIProposal).filter(models.AIProposal.id.in_(proposal_ids)).update(
                {models.AIProposal.message_id: message.id}, synchronize_session=False
            )
        db.commit()
    except IntegrityError:  # deleted this very moment
        db.rollback()
        return None
    return view_message(db, message, _proposals_of(db, chat_id).get(message.id, []))


# -- reading and deleting ---------------------------------------------------


def _proposals_of(db: Session, chat_id: int) -> Dict[int, List["models.AIProposal"]]:
    found: Dict[int, List[models.AIProposal]] = {}
    rows = db.query(models.AIProposal).filter(
        models.AIProposal.chat_id == chat_id,
        models.AIProposal.message_id.is_not(None),
        models.AIProposal.status != "replaced",
    ).order_by(models.AIProposal.id)
    for row in rows:
        found.setdefault(row.message_id, []).append(row)
    return found


def view_message(
    db: Session, message: "models.AIMessage", made: List["models.AIProposal"]
) -> Dict[str, Any]:
    code = message.error_code
    return {
        "id": message.id,
        "role": message.role,
        "text": message.text,
        "status": message.status,
        "created_at": message.created_at,
        "context": message.context,
        "tools": message.tools or [],
        "notice": {"code": code, "message": MESSAGES.get(code, MESSAGES["provider_error"])} if code else None,
        "model": message.model,
        "input_tokens": message.input_tokens,
        "output_tokens": message.output_tokens,
        "proposals": [proposals.view(db, row) for row in made],
    }


def list_chats(db: Session, user_id: Optional[int], limit: int = 100) -> List["models.AIChat"]:
    return (
        db.query(models.AIChat)
        .filter(models.AIChat.user_id == user_id)
        .order_by(models.AIChat.updated_at.desc(), models.AIChat.id.desc())
        .limit(limit)
        .all()
    )


def get_chat(db: Session, chat_id: int, user_id: Optional[int]) -> Dict[str, Any]:
    chat = _own(db, chat_id, user_id)
    made = _proposals_of(db, chat.id)
    return {
        "id": chat.id,
        "title": chat.title,
        "updated_at": chat.updated_at,
        "messages": [view_message(db, m, made.get(m.id, [])) for m in chat.messages],
    }


def delete_chat(db: Session, chat_id: int, user_id: Optional[int]) -> None:
    """The chat with its messages and proposals; the database cascades."""
    if not _delete(db, user_id, models.AIChat.id == chat_id):
        raise ChatNotFound()


def delete_all(db: Session, user_id: Optional[int]) -> int:
    return _delete(db, user_id)


def _delete(db: Session, user_id: Optional[int], *which: Any) -> int:
    count = db.query(models.AIChat).filter(models.AIChat.user_id == user_id, *which).delete(
        synchronize_session=False
    )
    db.commit()
    return count
