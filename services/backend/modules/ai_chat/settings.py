"""Which AI provider the install uses. The only code that reads the key.

The key is write-only, like the video library's: a response says whether one is
set and shows its last four characters, never more. It leaves this module only
inside a :class:`providers.Connection`, whose ``repr`` hides it.

**A key belongs to the address it was entered for.** Changing the provider or
the address clears the stored key unless the same request brings a new one. A
key from the environment is bound the same way: ``HOPPYBREW_AI_KEY`` is used
only for the provider or address in ``HOPPYBREW_AI_KEY_FOR``. Without that, an
admin's change of address in the app would send the operator's key to it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from config import settings as app_config
from Database.Models.ai_chat import AISettings

from .providers import (
    ANTHROPIC, ANTHROPIC_URL, COMPATIBLE, LABELS, MISTRAL, MISTRAL_URL, OPENAI, OPENAI_URL,
    RECOMMENDED, SUGGESTED_MODELS, Connection,
)
from .transport import clean_base_url

ROW_ID = 1
DEFAULT_DAILY_LIMIT = 50
MAX_DAILY_LIMIT = 1000
MAX_KEY_CHARS = 1000
FIXED_URLS = {MISTRAL: MISTRAL_URL, ANTHROPIC: ANTHROPIC_URL, OPENAI: OPENAI_URL}

UNSET: Any = object()


class SettingsRefused(ValueError):
    """The settings cannot be saved like this; ``str()`` says why."""


@dataclass(frozen=True)
class Resolved:
    """The settings in force. ``connection`` is None until they are complete."""

    enabled: bool
    connection: Optional[Connection]
    daily_limit: int


def _environment_key(provider: Optional[str], base_url: Optional[str]) -> Optional[str]:
    """The operator's key, if it is for this provider (or this address)."""
    key, belongs_to = app_config.AI_KEY, app_config.AI_KEY_FOR
    if not key or not belongs_to or not provider:
        return None
    if provider in FIXED_URLS:
        return key if belongs_to.lower() == provider else None
    try:
        return key if base_url and clean_base_url(belongs_to) == base_url else None
    except ValueError:
        return None


def mask(key: Optional[str]) -> Optional[str]:
    """``••••••••3f9c``; only bullets for a key too short to show part of."""
    if not key:
        return None
    return "•" * 8 + (key[-4:] if len(key) >= 16 else "")


def _row(db: Session) -> Optional[AISettings]:
    return db.get(AISettings, ROW_ID)


def _connection(row: AISettings) -> Optional[Connection]:
    if row.provider not in LABELS or not row.model:
        return None
    base_url = FIXED_URLS.get(row.provider) or row.base_url
    if not base_url:
        return None
    key = _environment_key(row.provider, row.base_url) or row.api_key
    if not key and row.provider != COMPATIBLE:
        return None
    return Connection(row.provider, base_url, row.model, key)


def recipient(connection: Connection) -> str:
    """Who the questions go to, for the people who ask them."""
    if connection.provider == COMPATIBLE:
        return urlsplit(connection.base_url).hostname or LABELS[COMPATIBLE]
    return LABELS[connection.provider]


def resolve(db: Session) -> Resolved:
    row = _row(db)
    if row is None:
        return Resolved(False, None, DEFAULT_DAILY_LIMIT)
    connection = _connection(row)
    return Resolved(bool(row.enabled and connection), connection, row.daily_limit)


def lookup_connection(db: Session) -> Connection:
    """For the list of models, which is asked before a model is chosen."""
    row = _row(db)
    if row is None or row.provider not in LABELS:
        raise SettingsRefused("Choose a provider first.")
    base_url = FIXED_URLS.get(row.provider) or row.base_url
    if not base_url:
        raise SettingsRefused("Enter the address of the AI server first.")
    key = _environment_key(row.provider, row.base_url) or row.api_key
    if not key and row.provider != COMPATIBLE:
        raise SettingsRefused("Enter the key first.")
    return Connection(row.provider, base_url, row.model or "", key)


def admin_view(db: Session) -> Dict[str, Any]:
    """What the settings card shows. Never the key."""
    row = _row(db) or AISettings(enabled=False, daily_limit=DEFAULT_DAILY_LIMIT)
    from_environment = _environment_key(row.provider, row.base_url)
    key = from_environment or row.api_key
    return {
        "provider": row.provider,
        "base_url": row.base_url,
        "model": row.model,
        "enabled": bool(row.enabled),
        "daily_limit": row.daily_limit,
        "has_key": bool(key),
        "key_hint": mask(key),
        "key_from_environment": bool(from_environment),
        # Set, but for another provider or address, or without saying for which.
        "environment_key_unused": bool(app_config.AI_KEY) and not from_environment,
        "providers": [
            {
                "key": key_, "label": label, "recommended": key_ == RECOMMENDED,
                "suggested_model": SUGGESTED_MODELS.get(key_),
            }
            for key_, label in LABELS.items()
        ],
    }


def _clean_key(value: str) -> Optional[str]:
    key = value.strip()
    if len(key) > MAX_KEY_CHARS or any(c.isspace() or not 32 < ord(c) < 127 for c in key):
        # The value is not repeated: it may be most of a real key.
        raise SettingsRefused("That is not a key. Paste it without spaces or line breaks.")
    return key or None


def save(
    db: Session, *, provider: Any = UNSET, base_url: Any = UNSET, api_key: Any = UNSET,
    model: Any = UNSET, enabled: Any = UNSET, daily_limit: Any = UNSET,
) -> None:
    """Change what was given; the caller commits.

    ``api_key``: left out or None keeps the stored one, ``""`` removes it.
    """
    row = db.query(AISettings).filter(AISettings.id == ROW_ID).with_for_update().first()
    if row is None:
        row = AISettings(id=ROW_ID, enabled=False, daily_limit=DEFAULT_DAILY_LIMIT)
        db.add(row)
    before = (row.provider, row.base_url)

    if provider is not UNSET:
        if provider is not None and provider not in LABELS:
            raise SettingsRefused("Choose one of the providers in the list.")
        row.provider = provider
    if row.provider != COMPATIBLE:
        row.base_url = None
    elif base_url is not UNSET:
        try:
            row.base_url = clean_base_url(base_url or "")
        except ValueError as exc:
            raise SettingsRefused(str(exc)) from None

    moved = (row.provider, row.base_url) != before
    if moved:
        row.api_key = None
        if model is UNSET:
            row.model = None
    if api_key is not UNSET and api_key is not None:
        row.api_key = _clean_key(api_key)
    if model is not UNSET:
        name = (model or "").strip()
        if len(name) > 200 or any(ord(c) < 32 for c in name):
            raise SettingsRefused("That is not the name of a model.")
        row.model = name or None
    if daily_limit is not UNSET and daily_limit is not None:
        row.daily_limit = daily_limit
    if enabled is not UNSET and enabled is not None:
        row.enabled = enabled
    if row.enabled and _connection(row) is None:
        if enabled is UNSET or not enabled:
            row.enabled = False  # it was on, and this change took a part away
        else:
            raise SettingsRefused(_missing(row))


def _missing(row: AISettings) -> str:
    if row.provider not in LABELS:
        return "Choose a provider before switching the chat on."
    if row.provider == COMPATIBLE and not row.base_url:
        return "Enter the address of the AI server before switching the chat on."
    if row.provider in FIXED_URLS and not (
        row.api_key or _environment_key(row.provider, None)
    ):
        return "Enter the key before switching the chat on."
    return "Choose a model before switching the chat on."
