"""A fake shop for the catalogue scraper tests (#690): no live HTTP.

``FixtureShop`` maps URLs to canned responses (fixture files under
``tests/fixtures/scrapers``, or bytes made in the test) and records every
request. A URL it does not know is a 404, so a scraper that wanders off its
fixtures fails loudly instead of reaching the network. ``fetcher()`` builds a
``PoliteFetcher`` on it whose sleeps are recorded, not slept.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Dict, List, Optional

from Services.Scrapers.polite_fetcher import PoliteFetcher

FIXTURES = Path(__file__).parent / "fixtures" / "scrapers"

ALLOW_ALL_ROBOTS = "User-agent: *\nDisallow:\n"


def fixture_bytes(*parts: str) -> bytes:
    return FIXTURES.joinpath(*parts).read_bytes()


def fixture_text(*parts: str) -> str:
    return FIXTURES.joinpath(*parts).read_text(encoding="utf-8")


def fixture_json(*parts: str):
    return json.loads(fixture_text(*parts))


class FakeResponse:
    def __init__(self, status: int, body: bytes, headers: Optional[dict] = None):
        self.status_code = status
        self.content = body
        self.headers = dict(headers or {})
        self.closed = False

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.content.decode("utf-8"))

    def iter_content(self, chunk_size: int = 65536):
        stream = io.BytesIO(self.content)
        while True:
            chunk = stream.read(chunk_size)
            if not chunk:
                return
            yield chunk

    def close(self):
        self.closed = True


class FixtureShop:
    def __init__(self, robots: str = ALLOW_ALL_ROBOTS, robots_url: Optional[str] = None):
        self.routes: Dict[str, List[FakeResponse]] = {}
        self.requests: List[dict] = []
        self.robots = robots
        self.robots_url = robots_url

    def add(
        self, url: str, body, *, status: int = 200, content_type: str = "text/html",
        headers=None, repeat: bool = True,
    ):
        if isinstance(body, str):
            body = body.encode("utf-8")
        elif not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body).encode("utf-8")
            content_type = "application/json"
        all_headers = {"Content-Type": content_type, **(headers or {})}
        response = FakeResponse(status, bytes(body), all_headers)
        response.repeat = repeat
        self.routes.setdefault(url, []).append(response)
        return self

    def __call__(self, url, *, headers, timeout, stream=False):
        self.requests.append({"url": url, "headers": dict(headers), "stream": stream})
        if url.endswith("/robots.txt") and url not in self.routes:
            return FakeResponse(200, self.robots.encode(), {"Content-Type": "text/plain"})
        queue = self.routes.get(url)
        if not queue:
            return FakeResponse(404, b"Not Found", {"Content-Type": "text/html"})
        response = queue[0]
        if len(queue) > 1 or not getattr(response, "repeat", True):
            queue.pop(0)
        return FakeResponse(response.status_code, response.content, response.headers)

    def urls(self) -> List[str]:
        return [r["url"] for r in self.requests]

    def fetcher(self, base_url: str, delay_seconds: float = 2.0, **kwargs) -> PoliteFetcher:
        self.sleeps: List[float] = []
        clock = {"now": 0.0}

        def sleep(seconds: float) -> None:
            self.sleeps.append(seconds)
            clock["now"] += seconds

        return PoliteFetcher(
            base_url,
            delay_seconds=delay_seconds,
            transport=self,
            sleep=sleep,
            clock=lambda: clock["now"],
            **kwargs,
        )


def png_bytes(size=(1200, 600), color=(200, 120, 40)) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="PNG")
    return out.getvalue()


def jpeg_bytes(size=(300, 300), color=(10, 120, 200)) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="JPEG", quality=85)
    return out.getvalue()
