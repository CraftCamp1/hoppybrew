"""Whether somebody agreed that their photos go to the AI provider.

A photo from a phone can show more than a label: a table, a street, people. So
nobody's photos are sent before they were told, once, who receives them. The
answer counts for the provider **and address** they were shown. When the
administrator changes either, it no longer matches and the question comes back.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

import Database.Models as models

from .providers import Connection


def _rows(db: Session, user_id: Optional[int]):
    return db.query(models.AIPhotoConsent).filter(models.AIPhotoConsent.user_id == user_id)


def given(db: Session, user_id: Optional[int], connection: Connection) -> bool:
    return (
        _rows(db, user_id)
        .filter(
            models.AIPhotoConsent.provider == connection.provider,
            models.AIPhotoConsent.base_url == connection.base_url,
        )
        .first()
        is not None
    )


def give(db: Session, user_id: Optional[int], connection: Connection) -> None:
    """For this provider and address, and for no earlier one any more."""
    _rows(db, user_id).delete(synchronize_session=False)
    db.add(models.AIPhotoConsent(
        user_id=user_id, provider=connection.provider, base_url=connection.base_url,
    ))
    db.commit()


def withdraw(db: Session, user_id: Optional[int]) -> None:
    _rows(db, user_id).delete(synchronize_session=False)
    db.commit()
