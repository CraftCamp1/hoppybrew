"""Rename an order: its rows and its attachments together (#715.2).

Edit Order used to change the reference on each of the order's rows and
leave its attachments where they were: under the old reference, which no
order had any more, so the invoices vanished from the order page.

``rename_order`` moves the rows of one order -- one supplier's rows with that
reference (#701) -- to the new reference, and with them the attachment rows
and their files, in one transaction. The files are moved before the commit;
if anything fails, the database is rolled back and every file moved so far
is put back, so the rows and the files never disagree.

Attachments have no supplier yet (#715.1, which needs a migration): they
belong to a reference. While another supplier's order still has the old
reference, the files stay with it, and the answer says so.

Session passed in, no FastAPI; refusals are ``StockLedgerError`` subclasses,
mapped to statuses in ``api/endpoints/order_attachments.py``.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from Database.Models.order_attachments import OrderAttachment
from Database.Models.stock_ledger import WantedItem
from Database.Schemas.stock_ledger import safe_order_reference
from modules.stock_ledger_service import StockLedgerError

logger = logging.getLogger(__name__)


class OrderNotFound(StockLedgerError):
    """No row of that supplier has that reference."""

    def __init__(self):
        super().__init__("Order not found")


class OrderReferenceEmpty(StockLedgerError):
    """The new reference is blank."""

    def __init__(self):
        super().__init__("The new order reference is empty")


class AttachmentPathOutside(StockLedgerError):
    """A stored attachment path that points outside the upload folder."""

    def __init__(self):
        super().__init__("An attachment of this order is stored outside the upload folder")


def attachment_folder(order_reference: str) -> str:
    """The folder under ``orders/`` an order's files are stored in."""
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in order_reference)


def _inside(upload_dir: Path, relative_path: str) -> Path:
    root = upload_dir.resolve()
    path = (upload_dir / relative_path).resolve()
    if root != path and root not in path.parents:
        raise AttachmentPathOutside()
    return path


def _move_back(moves: List[Tuple[Path, Path]]) -> None:
    for source, target in reversed(moves):
        try:
            os.replace(target, source)
        except OSError:
            logger.error("Could not move %s back to %s", target, source, exc_info=True)


def rename_order(
    db: Session,
    *,
    reference: str,
    supplier_id: Optional[int],
    new_reference: str,
    upload_dir: Path,
) -> dict:
    """Give the order of ``reference`` from ``supplier_id`` (``None``: the
    rows with no supplier) the reference ``new_reference``, stored with
    ``/ \\ ? # %`` as '-' as Edit Order always stored it.

    Answers the new reference, how many rows and attachments moved, and
    whether the attachments stayed because another order still has the old
    reference.
    """
    new_reference = (safe_order_reference(new_reference) or "").strip()
    if not new_reference:
        raise OrderReferenceEmpty()

    query = db.query(WantedItem).filter(WantedItem.order_reference == reference)
    if supplier_id is None:
        query = query.filter(WantedItem.ordered_from_supplier_id.is_(None))
    else:
        query = query.filter(WantedItem.ordered_from_supplier_id == supplier_id)
    rows = query.all()
    if not rows:
        raise OrderNotFound()

    answer = {
        "order_reference": new_reference,
        "supplier_id": supplier_id,
        "rows": len(rows),
        "attachments": 0,
        "attachments_kept": False,
    }
    if new_reference == reference:
        return answer

    moves: List[Tuple[Path, Path]] = []
    try:
        for row in rows:
            row.order_reference = new_reference
        db.flush()

        # Another supplier's order with the old reference keeps the files.
        shared = (
            db.query(WantedItem.id)
            .filter(WantedItem.order_reference == reference)
            .first()
            is not None
        )
        attachments = [] if shared else (
            db.query(OrderAttachment)
            .filter(OrderAttachment.order_reference == reference)
            .all()
        )
        folder = attachment_folder(new_reference)
        for attachment in attachments:
            attachment.order_reference = new_reference
            target_path = f"orders/{folder}/{attachment.stored_filename}"
            if target_path == attachment.file_path:
                continue
            source = _inside(upload_dir, attachment.file_path)
            target = _inside(upload_dir, target_path)
            if not source.exists():
                # Nothing to move: the row keeps saying where it was.
                logger.warning("Order attachment %s has no file at %s", attachment.id, source)
                continue
            if target.exists():
                raise FileExistsError(str(target))
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, target)
            moves.append((source, target))
            attachment.file_path = target_path
        db.commit()
    except Exception:
        db.rollback()
        _move_back(moves)
        raise

    # The old folder, once empty, is tidied away; best-effort.
    for old_folder in {source.parent for source, _ in moves}:
        try:
            old_folder.rmdir()
        except OSError:
            pass

    answer["attachments"] = len(attachments)
    answer["attachments_kept"] = shared and (
        db.query(OrderAttachment.id)
        .filter(OrderAttachment.order_reference == reference)
        .first()
        is not None
    )
    return answer
