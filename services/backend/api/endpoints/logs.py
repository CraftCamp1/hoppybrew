from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from config import settings

router = APIRouter()


class LogContentResponse(BaseModel):
    log_content: str

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "log_content": "[2024-03-21 10:15:09] INFO - Server started on port 8000\n"
                "[2024-03-21 10:17:45] ERROR - Failed to connect to fermentation sensor",
            }
        }
    )


# "/logs" here, "/api" from main.py: the URL is /api/logs, as it always was
# for the Log page (#378). It used to be spelled "/api/logs" in this decorator,
# which reached that URL only through the root mount of the API router.
@router.get(
    "/logs",
    response_model=LogContentResponse,
    summary="Download backend logs",
    response_description="Raw application logs collected from the service host.",
)
def get_logs():
    """Return the application log stream for debugging and support."""
    # Read from the same file the logger actually writes to (settings.LOG_FILE,
    # default /tmp/hoppybrew.log) first, then legacy fallbacks.
    # /tmp is the container's own, not a shared host directory, and is only
    # read here (bandit B108).
    log_paths = [
        settings.LOG_FILE,
        "/tmp/hoppybrew.log",  # nosec B108 # container-private /tmp
        "logs.log",  # default relative path
        "logs/logs.log",  # common logs directory
        "/home/app/logs/logs.log",  # explicit container path
    ]

    for path in log_paths:
        try:
            with open(path, "r", encoding="utf-8") as file:
                log_content = file.read()
                return LogContentResponse(log_content=log_content)
        except FileNotFoundError:
            continue
        except Exception as e:
            raise HTTPException(
                status_code=500, detail="Failed to read log file"
            ) from e

    # No log file found; return empty log content instead of erroring so the UI
    # can still load without failing hard when logs are not yet present.
    return LogContentResponse(log_content="")
