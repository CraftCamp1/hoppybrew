"""The global rate limit reaches the routes of an included router.

slowapi's middleware looks the handler up in ``app.routes`` and exempts a
request it finds none for. A FastAPI release that nests included routers there
switches the limit off without an error, so this runs the installed fastapi,
starlette and slowapi together, set up the way ``main.py`` does.
"""

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from slowapi import Limiter
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address


def test_the_default_limit_applies_to_an_included_router():
    app = FastAPI()
    app.state.limiter = Limiter(key_func=get_remote_address, default_limits=["3/minute"])
    app.add_middleware(SlowAPIMiddleware)
    router = APIRouter()

    @router.get("/ping")
    def ping():
        return "pong"

    app.include_router(router, prefix="/api")
    client = TestClient(app)

    assert [client.get("/api/ping").status_code for _ in range(5)] == [200, 200, 200, 429, 429]
