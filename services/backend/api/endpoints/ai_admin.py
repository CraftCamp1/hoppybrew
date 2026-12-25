# api/endpoints/ai_admin.py
#
# Setting up the AI chat, for an admin: provider, key, model, daily limit and
# the switch. The key goes in and never comes out: not in an answer, and not in
# the words of an error either (``_QuietRoute``).

import asyncio
import time
from datetime import date
from typing import Any, Callable, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from Database.Schemas.strict_input import WriteModel
from database import get_db
from modules.ai_chat import providers, settings, transport, turn
from modules.ai_chat.errors import AIError, redact

#: A model on a home server may have to be loaded first.
TEST_SECONDS = 120.0


class _QuietRoute(APIRoute):
    """A 422 without ``input``. FastAPI repeats what was sent, and what is sent
    here can be a key."""

    def get_route_handler(self) -> Callable:
        handler = super().get_route_handler()

        async def quiet(request: Request) -> Any:
            try:
                return await handler(request)
            except RequestValidationError as exc:
                raise RequestValidationError([
                    {"type": e["type"], "loc": e["loc"], "msg": e["msg"]} for e in exc.errors()
                ]) from None

        return quiet


router = APIRouter(route_class=_QuietRoute)


class ProviderChoice(BaseModel):
    key: str
    label: str
    recommended: bool = False
    # Filled in when the provider is chosen; the admin can change it.
    suggested_model: Optional[str] = None


class AISettingsView(BaseModel):
    provider: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None
    enabled: bool
    daily_limit: int
    has_key: bool
    # The last four characters behind bullets, or bullets only.
    key_hint: Optional[str] = None
    # HOPPYBREW_AI_KEY is in use, and wins over a key typed here.
    key_from_environment: bool
    # HOPPYBREW_AI_KEY is set, but not for this provider or address.
    environment_key_unused: bool
    providers: List[ProviderChoice]


class AISettingsUpdate(WriteModel):
    """Only what is sent changes. Another provider or address drops the key."""

    provider: Optional[str] = Field(None, max_length=20)
    base_url: Optional[str] = Field(None, max_length=2000)
    # Left out or null: keep the stored key. "": remove it.
    api_key: Optional[str] = None
    model: Optional[str] = Field(None, max_length=1000)
    enabled: Optional[bool] = None
    daily_limit: Optional[int] = Field(None, ge=1, le=settings.MAX_DAILY_LIMIT)


class ModelChoice(BaseModel):
    id: str
    name: str
    # The provider's other names for the same model.
    aliases: List[str] = []
    released: Optional[date] = None
    recommended: bool = False


class TestResult(BaseModel):
    __test__ = False  # not a pytest class

    ok: bool
    message: str
    # The provider's own words, without anything that looks like a key.
    detail: Optional[str] = None
    seconds: float


@router.get("/ai/admin/settings", response_model=AISettingsView)
def get_settings(db: Session = Depends(get_db)):
    return settings.admin_view(db)


@router.put("/ai/admin/settings", response_model=AISettingsView)
def put_settings(payload: AISettingsUpdate, db: Session = Depends(get_db)):
    before = settings.resolve(db)
    try:
        settings.save(db, **{key: getattr(payload, key) for key in payload.model_fields_set})
    except settings.SettingsRefused as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from None
    db.commit()
    after = settings.resolve(db)
    if not after.enabled or after.connection != before.connection:
        turn.stop_everything()
    return settings.admin_view(db)


def _connection(db: Session, model: bool) -> providers.Connection:
    """The saved connection; the session is given back before the provider is
    asked, which can take a while."""
    try:
        connection = settings.lookup_connection(db)
        if model and not connection.model:
            raise settings.SettingsRefused("Choose a model first.")
        return connection
    except settings.SettingsRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    finally:
        db.close()


@router.get("/ai/admin/models", response_model=List[ModelChoice])
async def get_models(db: Session = Depends(get_db)):
    """The models the provider lists for the saved key."""
    connection = await asyncio.to_thread(_connection, db, False)
    try:
        async with asyncio.timeout(30):
            return await providers.list_models(connection)
    except TimeoutError:
        raise HTTPException(status_code=502, detail=AIError("timeout").message) from None
    except AIError as exc:
        raise HTTPException(status_code=502, detail=exc.message) from None


_TEST_TOOL = providers.ToolSpec(
    "get_time", "The current time. Not needed for this test.",
    {"type": "object", "properties": {}},
)


@router.post("/ai/admin/test", response_model=TestResult)
async def test_settings(db: Session = Depends(get_db)):
    """One very small question with the saved settings, tools included: the
    same kind of request a chat makes, so what works here works there."""
    connection = await asyncio.to_thread(_connection, db, True)
    started = time.monotonic()

    def result(ok: bool, message: str, detail: str = "") -> dict:
        return {
            "ok": ok, "message": message, "seconds": round(time.monotonic() - started, 1),
            "detail": redact(detail, connection.api_key) or None,
        }

    conversation = providers.conversation(
        connection, "Answer with one word.", [], "Reply with the word OK.", [_TEST_TOOL]
    )
    try:
        async with asyncio.timeout(TEST_SECONDS):
            async with transport.open_client(private_ok=connection.private_ok) as client:
                async for _piece in conversation.round(client):
                    pass
    except TimeoutError:
        return result(False, AIError("timeout").message)
    except AIError as exc:
        return result(False, exc.message, exc.detail)
    return result(True, f"It works. {connection.model} answered.")
