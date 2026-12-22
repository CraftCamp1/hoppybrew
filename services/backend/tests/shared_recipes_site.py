"""The public recipe collection, without a network: what the tests fetch from.

``Site`` is built from ``tests/fixtures/shared_recipes/`` and stands in for
``modules.shared_recipes._http_get``, the one place a request leaves from.
"""

import copy
import json
from pathlib import Path

import requests

FIXTURES = Path(__file__).parent / "fixtures" / "shared_recipes"
INDEX = json.loads((FIXTURES / "index.json").read_text(encoding="utf-8"))
BASE = "https://recipes.example.org/shared/"


class Answer:
    def __init__(self, status=200, body=b"", headers=None):
        self.status_code = status
        self.headers = requests.structures.CaseInsensitiveDict(headers or {})
        self.body = body
        self.closed = False

    def iter_content(self, size):
        for start in range(0, len(self.body), size):
            yield self.body[start:start + size]

    def close(self):
        self.closed = True


class Site:
    """A static site: ``files`` by path, or an exception to raise for all."""

    def __init__(self):
        self.files = {"index.json": copy.deepcopy(INDEX)}
        for path in (FIXTURES / "recipes").glob("*.json"):
            self.files[f"recipes/{path.name}"] = json.loads(path.read_text(encoding="utf-8"))
        self.down = None
        self.requests = []
        self.answers = []

    def get(self, url, headers):
        self.requests.append((url, dict(headers)))
        if self.down:
            raise self.down
        assert url.startswith(BASE)
        content = self.files.get(url.removeprefix(BASE))
        if content is None:
            answer = Answer(404)
        elif isinstance(content, Answer):
            answer = content
        else:
            body = content if isinstance(content, bytes) else json.dumps(content).encode()
            tag = f'"{hash(body) & 0xffffffff:x}"'
            if headers.get("If-None-Match") == tag:
                answer = Answer(304, headers={"ETag": tag})
            else:
                answer = Answer(200, body, {"ETag": tag})
        self.answers.append(answer)
        return answer
