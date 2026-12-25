# api/endpoints/ai_chat.py
#
# The AI chat for every signed-in user (docs/ai-chat.md): ask, stop, read and
# delete one's own chats, and decide about a proposal. The settings are in
# ``ai_admin.py``.
#
# While the chat is off every route here answers 404, as if it did not exist,
# except ``/ai/status``, which says only that it is off.

import logging
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from api import ai_tools
from auth import owner_id_of, require_active_user, require_writer
from Database.Schemas.strict_input import WriteModel
from database import get_db, get_session_local
from modules.ai_chat import chats, photo_consent, prompt, proposals, settings, turn
from modules.batch_service import BatchError
from modules.recipe_service import RecipeError

logger = logging.getLogger(__name__)


def in_use(db: Session = Depends(get_db)) -> settings.Resolved:
    """The settings in force; 404 while the chat is off."""
    resolved = settings.resolve(db)
    if not resolved.enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    return resolved


router = APIRouter()
when_on = [Depends(in_use)]


class AIStatus(BaseModel):
    enabled: bool
    # Only while it is on: who the questions go to, and how many are left.
    provider: Optional[str] = None
    model: Optional[str] = None
    daily_limit: Optional[int] = None
    used_today: Optional[int] = None
    # Did this person agree that their journal photos go to that provider?
    photos_agreed: Optional[bool] = None


class PhotoConsent(WriteModel):
    # The ``provider`` of ``/ai/status`` that the person was shown.
    provider: str = Field(max_length=300)


class PageContext(WriteModel):
    kind: Literal["recipe", "batch"]
    id: int = Field(ge=1, le=2_147_483_647)


class Question(WriteModel):
    # Left out for a new chat.
    chat_id: Optional[int] = Field(None, ge=1, le=2_147_483_647)
    text: str = Field(max_length=chats.MAX_QUESTION_CHARS)
    # The page the user is on, unless they switched that off.
    context: Optional[PageContext] = None

    @field_validator("text")
    @classmethod
    def _something(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Write a question first.")
        return value


class ChatSummary(BaseModel):
    id: int
    title: str
    updated_at: datetime


class Notice(BaseModel):
    code: str
    message: str


class ProposalView(BaseModel):
    id: int
    kind: Literal["new", "change", "batch"]
    status: Literal["open", "accepted", "dismissed", "replaced"]
    recipe_id: Optional[int] = None
    saved_recipe_id: Optional[int] = None
    # Kind "batch": the batch whose profiles this suggests.
    batch_id: Optional[int] = None
    # The recipe or batch is no longer the one this was made from.
    stale: bool
    name: str
    beverage_type: str
    reason: str
    # ``{"before": {...} or None, "after": {...}}``: og, fg, abv, ibu, colour.
    figures: Dict[str, Any]
    # ``[{"group", "label", "before", "after", "kind"}]``
    changes: List[Dict[str, Any]]
    facts: Any = None
    ingredients: Any = None
    warnings: List[str] = Field(default_factory=list)


class ChatMessage(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    text: str
    status: Literal["complete", "stopped", "error"]
    created_at: datetime
    context: Optional[Dict[str, Any]] = None
    # What the answer looked up, in words.
    tools: List[str]
    notice: Optional[Notice] = None
    model: Optional[str] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    proposals: List[ProposalView]


class Chat(ChatSummary):
    messages: List[ChatMessage]


class Accept(WriteModel):
    # "update": change the recipe or batch the proposal was made for. "new":
    # save the proposal as a recipe of its own.
    mode: Literal["update", "new"]


@router.get("/ai/status", response_model=AIStatus, response_model_exclude_none=True)
def get_status(db: Session = Depends(get_db), user=Depends(require_active_user)):
    resolved = settings.resolve(db)
    if not resolved.enabled:
        return {"enabled": False}
    return {
        "enabled": True,
        "provider": settings.recipient(resolved.connection),
        "model": resolved.connection.model,
        "daily_limit": resolved.daily_limit,
        "used_today": chats.used_today(db, owner_id_of(user)),
        "photos_agreed": photo_consent.given(db, owner_id_of(user), resolved.connection),
    }


@router.put("/ai/photo-consent", status_code=204)
def agree_to_photos(
    payload: PhotoConsent,
    resolved: settings.Resolved = Depends(in_use),
    db: Session = Depends(get_db),
    user=Depends(require_active_user),
):
    """My journal photos may go to this provider, when I ask to have one read.

    409 when it is not the provider any more: it changed after the question.
    """
    if payload.provider != settings.recipient(resolved.connection):
        raise HTTPException(
            status_code=409,
            detail="The AI provider has changed. Look again at who receives your photos.",
        )
    photo_consent.give(db, owner_id_of(user), resolved.connection)
    return Response(status_code=204)


@router.delete("/ai/photo-consent", status_code=204)
def withdraw_photos(db: Session = Depends(get_db), user=Depends(require_active_user)):
    """Ask me again before the next photo. Also while the chat is off."""
    photo_consent.withdraw(db, owner_id_of(user))
    return Response(status_code=204)


def _open_page(db: Session, context: ai_tools.Context, page: PageContext):
    """``(what is stored, what the model is told)`` about the open page."""
    try:
        data = ai_tools.page_summary(db, context, page.kind, page.id)
    except Exception:
        # The question can still be asked, and the model can use its tools.
        logger.exception("AI chat: the open %s could not be read", page.kind)
        db.rollback()
        data = None
    if data is None:
        return None, None
    return (
        {"kind": page.kind, "id": page.id, "name": data.get("name")},
        {"kind": page.kind, "data": ai_tools.as_text(data)},
    )


@router.post(
    "/ai/chat",
    response_class=Response,
    responses={200: {"content": {"text/event-stream": {}}, "description": (
        "Server-sent events, one JSON object each, with a ``type``: ``start`` (chat_id, title), "
        "``text`` (delta), ``tool`` (label), ``proposal`` (proposal), ``error`` (code, message) "
        "and ``done`` (message: the stored answer)."
    )}},
)
def ask(
    payload: Question,
    resolved: settings.Resolved = Depends(in_use),
    db: Session = Depends(get_db),
    user=Depends(require_active_user),
):
    """Ask a question; the answer streams back.

    Not ``async``: what happens here is database work, in a worker thread as
    everywhere else. The stream itself runs in the event loop, after the thread
    and the session have been given back.
    """
    user_id = owner_id_of(user)
    try:
        token = turn.running.claim(user_id)
    except turn.Busy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    try:
        stored, page, earlier = None, None, []
        if payload.chat_id is not None:
            earlier = chats.proposal_notes(db, payload.chat_id, user_id)
        if payload.context is not None:
            stored, page = _open_page(
                db, ai_tools.Context(user_id=user_id, chat_id=0), payload.context
            )
        asked = chats.ask(
            db, user_id, payload.chat_id, payload.text, stored, resolved.daily_limit
        )
        answer = turn.Turn(
            user_id=user_id, token=token, chat_id=asked.chat_id, title=asked.title,
            connection=resolved.connection, system=prompt.SYSTEM, past=asked.past,
            question=prompt.question(
                payload.text, today=chats.today(), page=page, proposals=earlier
            ),
            tools=ai_tools, session=get_session_local(),
        )
    except Exception as exc:
        turn.running.release(user_id, token)
        db.rollback()
        if isinstance(exc, chats.ChatNotFound):
            raise HTTPException(status_code=404, detail=str(exc)) from None
        if isinstance(exc, chats.ChatFull):
            raise HTTPException(status_code=409, detail=str(exc)) from None
        if isinstance(exc, chats.DailyLimitReached):
            raise HTTPException(status_code=429, detail=str(exc)) from None
        raise
    # FastAPI closes the session after the response, which is minutes away.
    db.close()
    return turn.AnswerResponse(answer)


@router.post("/ai/chats/{chat_id}/stop", status_code=204, dependencies=when_on)
def stop(chat_id: int, user=Depends(require_active_user)):
    """Stop the answer being written in this chat, if there is one."""
    turn.stop(owner_id_of(user), chat_id)
    return Response(status_code=204)


@router.get("/ai/chats", response_model=List[ChatSummary], dependencies=when_on)
def list_chats(db: Session = Depends(get_db), user=Depends(require_active_user)):
    return [
        {"id": c.id, "title": c.title, "updated_at": c.updated_at}
        for c in chats.list_chats(db, owner_id_of(user))
    ]


@router.get("/ai/chats/{chat_id}", response_model=Chat, dependencies=when_on)
def get_chat(chat_id: int, db: Session = Depends(get_db), user=Depends(require_active_user)):
    try:
        return chats.get_chat(db, chat_id, owner_id_of(user))
    except chats.ChatNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None


@router.delete("/ai/chats/{chat_id}", status_code=204, dependencies=when_on)
def delete_chat(chat_id: int, db: Session = Depends(get_db), user=Depends(require_active_user)):
    user_id = owner_id_of(user)
    turn.stop(user_id, chat_id)
    try:
        chats.delete_chat(db, chat_id, user_id)
    except chats.ChatNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    return Response(status_code=204)


@router.delete("/ai/chats", status_code=204, dependencies=when_on)
def delete_all_chats(db: Session = Depends(get_db), user=Depends(require_active_user)):
    user_id = owner_id_of(user)
    turn.stop(user_id)
    chats.delete_all(db, user_id)
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Proposals: a person decides
# ---------------------------------------------------------------------------

_PROPOSAL_STATUS = {
    proposals.ProposalNotFound: 404,
    proposals.ProposalClosed: 409,
    proposals.ProposalStale: 409,
    proposals.RecipeGone: 409,
    proposals.BatchChanged: 409,
}


def _refused(exc: proposals.ProposalError) -> HTTPException:
    return HTTPException(status_code=_PROPOSAL_STATUS[type(exc)], detail=str(exc))


@router.post(
    "/ai/proposals/{proposal_id}/accept", response_model=ProposalView, dependencies=when_on
)
def accept_proposal(
    proposal_id: int,
    payload: Accept,
    db: Session = Depends(get_db),
    user=Depends(require_writer),
):
    """Save a proposal: the user's click, and the only way it is saved."""
    try:
        done = proposals.accept(db, proposal_id, owner_id_of(user), payload.mode)
    except proposals.ProposalError as exc:
        raise _refused(exc) from None
    except (RecipeError, BatchError) as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from None
    return proposals.view(db, done)


@router.post(
    "/ai/proposals/{proposal_id}/dismiss", response_model=ProposalView, dependencies=when_on
)
def dismiss_proposal(
    proposal_id: int, db: Session = Depends(get_db), user=Depends(require_active_user)
):
    try:
        return proposals.view(db, proposals.dismiss(db, proposal_id, owner_id_of(user)))
    except proposals.ProposalError as exc:
        raise _refused(exc) from None
