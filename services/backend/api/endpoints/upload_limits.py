"""The request size caps, for the frontend to check a file before sending it (#554).

Without these numbers the browser uploads a file of any size and only learns
from the 413 that it was too large -- after sending all of it. The numbers
are the ones ``utils/upload_limits.py`` enforces, read at request time so an
environment override shows up here too. Nothing secret: each is already in
the 413 a request past it gets.
"""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from utils.upload_limits import limits_for_clients

router = APIRouter()


class UploadLimits(BaseModel):
    """Every size in bytes."""

    attachment: int
    xml_import: int
    brewfather_import: int
    supplier_import: int
    supplier_import_rows: int
    json_body: int
    bulk_import_json: int

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "attachment": 20971520,
                "xml_import": 10485760,
                "brewfather_import": 20971520,
                "supplier_import": 5242880,
                "supplier_import_rows": 10000,
                "json_body": 1048576,
                "bulk_import_json": 10485760,
            }
        }
    )


@router.get(
    "/upload-limits",
    response_model=UploadLimits,
    summary="Request size limits",
    response_description=(
        "attachment: recipe photo and recipe/order attachments; xml_import: "
        "BeerXML and references; brewfather_import; supplier_import (and its "
        "row cap); json_body: any other request; bulk_import_json: the beer-"
        "style and substitute bulk imports."
    ),
)
def get_upload_limits() -> UploadLimits:
    return UploadLimits(**limits_for_clients())
