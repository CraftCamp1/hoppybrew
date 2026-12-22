"""The AI chat's stream through the real server: uvicorn, ``asgi:app`` and all
of its middleware, over sockets.

``TestClient`` reads a response to its end before it hands it over, so it
cannot show what these tests are about: that pieces arrive while the provider
is still writing, that nothing of the server is held meanwhile (the database
pool here has exactly one connection), and that leaving stops the provider.
"""

import itertools
import json
import threading
import time

import httpx
import pytest
import uvicorn
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

import asgi
import config
import Database.Models as models
from Database.Models.users import UserRole
from api.endpoints import ai_chat
from database import Base, get_db
from main import app
from modules.ai_chat import turn
from tests.ai_fakes import FAKE_KEY, FakeProvider, Reply, compatible
from tests.test_authz_viewer_reads import PASSWORD, _user

FIRST = compatible("Hello there").chunks[:4]
REST = compatible("Hello there").chunks[4:]


def wait_for(condition, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def engine(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path}/chat.db", connect_args={"check_same_thread": False},
        poolclass=QueuePool, pool_size=1, max_overflow=0, pool_timeout=5,
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def server(engine, monkeypatch):
    """The app as the container serves it, sign-in on."""
    make = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def sessions():
        with make() as db:
            yield db

    fake = FakeProvider()
    with make() as db:
        _user(db, "brewer", UserRole.brewer)
        db.add(models.AISettings(
            id=1, provider="compatible", base_url=fake.url, model="fake-1", api_key=FAKE_KEY,
            enabled=True, daily_limit=1000,
        ))
        db.commit()
    app.dependency_overrides[get_db] = sessions
    monkeypatch.setattr(ai_chat, "get_session_local", lambda: make)
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    monkeypatch.delenv("TESTING", raising=False)  # or the sign-in middleware steps aside

    uvicorn_server = uvicorn.Server(uvicorn.Config(
        asgi.app, host="127.0.0.1", port=0, lifespan="off", log_level="warning"))
    thread = threading.Thread(target=uvicorn_server.run, daemon=True)
    thread.start()
    assert wait_for(lambda: uvicorn_server.started)
    port = uvicorn_server.servers[0].sockets[0].getsockname()[1]
    with httpx.Client(base_url=f"http://127.0.0.1:{port}/api", timeout=20, trust_env=False) as client:
        token = client.post("/auth/token", data={"username": "brewer", "password": PASSWORD}).json()
        client.headers["Authorization"] = f"Bearer {token['access_token']}"
        client.fake, client.make = fake, make
        yield client
    uvicorn_server.should_exit = True
    thread.join(10)
    turn.running._places.clear()  # a failed test must not fail the next
    fake.close()


def read_until(lines, kind):
    for line in lines:
        if line.startswith("data: "):
            event = json.loads(line[6:])
            if event["type"] == kind:
                return event
    raise AssertionError(f"no {kind}")


def test_pieces_arrive_while_the_provider_is_still_writing(server, engine, monkeypatch):
    monkeypatch.setattr(turn, "HEARTBEAT_SECONDS", 0.2)
    gate = threading.Event()

    def slowly(_body):
        def chunks():
            yield from FIRST
            gate.wait(10)
            yield from REST
        return Reply(chunks=chunks())

    server.fake.says(slowly)
    with server.stream("POST", "/ai/chat", json={"text": "Hi"}) as response:
        assert response.status_code == 200 and "content-encoding" not in response.headers
        lines = response.iter_lines()
        assert read_until(lines, "text")["delta"]
        # The answer hangs. The one connection of the pool is free, and the
        # rest of the app answers as if nothing were going on.
        assert wait_for(lambda: engine.pool.checkedout() == 0, 1)
        started = time.monotonic()
        for _ in range(20):
            assert server.get("/recipes").status_code == 200
        assert time.monotonic() - started < 5
        assert any(line == ": waiting" for line in itertools.islice(lines, 10))
        assert server.post("/ai/chat", json={"text": "Me too"}).status_code == 409
        gate.set()
        assert read_until(lines, "done")["message"]["text"] == "Hello there"
    assert not server.fake.hung_up.is_set()


def test_more_answers_than_worker_threads(server, engine, monkeypatch):
    """Fifty at once, with forty worker threads and one database connection."""
    monkeypatch.setattr(turn, "MAX_AT_ONCE", 60)
    people = itertools.count(1000)
    monkeypatch.setattr(ai_chat, "owner_id_of", lambda _user: next(people))
    gate = threading.Event()

    def hanging(_body):
        def chunks():
            yield from FIRST
            gate.wait(30)
            yield from REST
        return Reply(chunks=chunks())

    server.fake.says(hanging)
    answers = []

    def one():
        response = httpx.post(
            f"{server.base_url}ai/chat", json={"text": "Hi"}, headers=server.headers, timeout=60)
        answers.append(response.text)

    threads = [threading.Thread(target=one) for _ in range(50)]
    for number, thread in enumerate(threads, start=1):
        # One after the other: a crowd at the door is not what this is about.
        thread.start()
        assert wait_for(lambda: len(server.fake.posts) == number)
    started = time.monotonic()
    assert server.get("/recipes").status_code == 200
    assert time.monotonic() - started < 1
    # A session is closed just after its response is sent.
    assert wait_for(lambda: engine.pool.checkedout() == 0, 1)
    gate.set()
    for thread in threads:
        thread.join(30)
    assert sum('"type":"done"' in text for text in answers) == 50


def _endless(_body):
    def chunks():
        yield from FIRST
        for _ in range(400):
            time.sleep(0.05)
            yield b": still here\n\n"
    return Reply(chunks=chunks())


def test_leaving_stops_the_provider_and_keeps_what_came(server):
    server.fake.says(_endless)
    with server.stream("POST", "/ai/chat", json={"text": "Hi"}) as response:
        lines = response.iter_lines()  # kept: httpx hangs up when it is dropped
        chat_id = read_until(lines, "start")["chat_id"]
        read_until(lines, "text")
    assert server.fake.hung_up.wait(3), "the provider was left writing"
    assert wait_for(lambda: turn.running.turns() == [])
    messages = server.get(f"/ai/chats/{chat_id}").json()["messages"]
    assert messages[1]["status"] == "stopped" and messages[1]["text"].startswith("Hello")
    # And the next question is welcome.
    server.fake.says(compatible("Ok"))
    assert '"done"' in server.post("/ai/chat", json={"text": "Hi"}).text


@pytest.mark.parametrize("how", ["stop", "delete", "switch off"])
def test_an_answer_is_stopped_from_elsewhere(server, how):
    server.fake.says(_endless)
    with server.stream("POST", "/ai/chat", json={"text": "Hi"}) as response:
        lines = response.iter_lines()
        chat_id = read_until(lines, "start")["chat_id"]
        read_until(lines, "text")
        if how == "stop":
            assert server.post(f"/ai/chats/{chat_id}/stop").status_code == 204
        elif how == "delete":
            assert server.delete(f"/ai/chats/{chat_id}").status_code == 204
        else:
            turn.stop_everything()
        done = read_until(lines, "done")
    assert server.fake.hung_up.wait(3)
    if how == "delete":
        assert done["message"] is None or done["message"]["status"] == "stopped"
        assert server.get("/ai/chats").json() == []
    else:
        assert done["message"]["status"] == "stopped"


def test_a_silent_provider_is_left_when_the_reader_goes(server):
    """No byte has come yet, so only the connection itself says that it ended."""
    server.fake.says(Reply(chunks=[1.0, b": hello\n\n", 0.3, b": hello\n\n", 0.3, b": hello\n\n"]))
    with server.stream("POST", "/ai/chat", json={"text": "Hi"}) as response:
        lines = response.iter_lines()
        read_until(lines, "start")
        assert wait_for(lambda: server.fake.posts)
    assert wait_for(lambda: turn.running.turns() == [], 2)
    assert server.fake.hung_up.wait(5)
