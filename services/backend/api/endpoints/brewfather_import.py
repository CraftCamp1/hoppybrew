import json

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy.orm import Session

from auth import owner_id_of, require_writer
from database import get_db
from Database.Models.users import Users
from modules.brewfather_importer import import_brewfather_export
from utils.upload_limits import brewfather_limit, read_upload_capped


router = APIRouter()


class BrewfatherImportResponse(BaseModel):
    message: str
    stats: dict


@router.post(
    "/imports/brewfather",
    response_model=BrewfatherImportResponse,
    summary="Import Brewfather export JSON",
)
async def import_brewfather(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: Optional[Users] = Depends(require_writer),
):
    # In chunks: past MAX_BREWFATHER_UPLOAD_SIZE it is a 413 before the rest
    # is read (utils/upload_limits.py).
    raw = await read_upload_capped(file, brewfather_limit())
    # The owner is read here, in the request, rather than inside the threadpool
    # function: the signed-in user is a property of the request (#444).
    owner_id = owner_id_of(current_user)
    # JSON decode + import + DB writes run in a threadpool so this async handler
    # never blocks the event loop (#230).
    return await run_in_threadpool(_import_brewfather_sync, raw, db, owner_id)


def _import_brewfather_sync(
    raw: bytes, db: Session, owner_id: Optional[int] = None
) -> BrewfatherImportResponse:
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=400, detail="Provided file is not valid JSON"
        ) from exc

    if not isinstance(payload, dict) or "data" not in payload:
        raise HTTPException(
            status_code=400,
            detail="Provided file is not a Brewfather export",
        )

    stats = import_brewfather_export(db, payload, owner_id=owner_id)
    db.commit()
    return BrewfatherImportResponse(
        message="Brewfather export imported successfully",
        stats=stats.as_dict(),
    )
