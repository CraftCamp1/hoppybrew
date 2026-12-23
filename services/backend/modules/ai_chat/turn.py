"""One answer: the conversation with the provider, its tools and its stream.

What this has to get right is mostly about not getting in the way:

- **Nothing is held while the provider writes.** The provider is read in an
  asyncio task, not in one of the server's worker threads. Every database step
  (a tool, the final save) opens its own short session in a thread and closes
  it. An answer that takes ten minutes occupies a socket and some memory.
- **It ends.** A deadline for the whole answer, a cap on rounds of tools, on
  what tools return and on the text; and one answer at a time per person, with
  a few at a time for the whole server.
- **Leaving stops it.** The page closing its connection, or the Stop button,
  cancels the task, which closes the connection to the provider: it stops
  writing, and charging. What was written until then is kept.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from typing import Any, AsyncIterator, Callable, Dict, List, Optional

from starlette.responses import StreamingResponse

from . import chats, providers, transport
from .errors import MESSAGES, AIError, redact
from .providers import Connection, ToolCall, ToolResult

logger = logging.getLogger(__name__)

#: One whole answer, look-ups included.
TOTAL_SECONDS = 600.0
#: Rounds in which the model may use tools. Then it has to answer.
MAX_ROUNDS = 8
#: Everything the tools of one answer return, together.
MAX_LOOKED_UP_CHARS = 60_000
MAX_ANSWER_CHARS = 60_000
#: Answers being written at the same time, on the whole server.
MAX_AT_ONCE = 8
#: A quiet stream gets a comment this often, so that a proxy between the
#: browser and the server does not take it for dead.
HEARTBEAT_SECONDS = 10.0
#: Pieces waiting for a browser that reads slowly; then the provider waits too.
QUEUE_SIZE = 256


class Busy(Exception):
    pass


class _Running:
    """Who is being answered now. One process, so a dict is enough."""

    def __init__(self):
        self._lock = threading.Lock()
        self._places: Dict[Optional[int], Dict[str, Any]] = {}

    def claim(self, user_id: Optional[int]) -> object:
        now = time.monotonic()
        with self._lock:
            # Nothing outlives the deadline; a place that did was lost.
            for key, place in list(self._places.items()):
                if now - place["since"] > TOTAL_SECONDS + 60:
                    del self._places[key]
            if user_id in self._places:
                raise Busy("The previous answer is still being written. Stop it first, or wait.")
            if len(self._places) >= MAX_AT_ONCE:
                raise Busy("Too many answers are being written right now. Try again in a minute.")
            token = object()
            self._places[user_id] = {"token": token, "since": now, "turn": None}
            return token

    def attach(self, user_id: Optional[int], token: object, turn: "Work") -> None:
        with self._lock:
            place = self._places.get(user_id)
            if place and place["token"] is token:
                place["turn"] = turn

    def release(self, user_id: Optional[int], token: object) -> None:
        with self._lock:
            place = self._places.get(user_id)
            if place and place["token"] is token:
                del self._places[user_id]

    def turns(self) -> List["Work"]:
        with self._lock:
            return [p["turn"] for p in self._places.values() if p["turn"] is not None]


running = _Running()


def stop(user_id: Optional[int], chat_id: Optional[int] = None) -> bool:
    """Stop this person's answer (in this chat). True when there was one."""
    for turn in running.turns():
        if turn.user_id == user_id and chat_id in (None, turn.chat_id):
            turn.stop()
            return True
    return False


def stop_everything() -> None:
    """The chat was switched off, or now goes to somebody else."""
    for turn in running.turns():
        turn.stop()


class Work:
    """Something a provider does for one person, streamed to their browser.

    What the answer to a question (:class:`Turn`) and the reading of a photo
    (``photo_reading.PhotoReading``) have in common: it runs in a task of its
    own, can be stopped from any thread, ends when the browser leaves, and says
    something every few seconds so that no proxy takes it for dead. ``_run``
    does the work, gives the place back and puts None in the queue at its end.
    """

    #: The chat it is an answer in; None when it is not in one.
    chat_id: Optional[int] = None

    def __init__(self, user_id: Optional[int], token: object):
        self.user_id = user_id
        self._token = token
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=QUEUE_SIZE)
        self._task: Optional[asyncio.Task] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._ending = False
        self._reader_gone = False
        running.attach(user_id, token, self)

    async def _run(self) -> None:
        raise NotImplementedError

    # -- control ------------------------------------------------------------

    def stop(self) -> None:
        """From any thread."""
        loop = self._loop
        if loop is None:
            self._ending = True  # before it began: it will not begin
        else:
            loop.call_soon_threadsafe(self._cancel)

    def _cancel(self) -> None:
        # Once: a second cancel would hit the saving of what there is.
        if self._task is not None and not self._ending:
            self._ending = True
            self._task.cancel()

    def reader_left(self) -> None:
        """The connection to the browser is gone (or finished)."""
        self._reader_gone = True
        while not self._queue.empty():  # let a waiting put() through
            self._queue.get_nowait()
        self._cancel()

    # -- the stream to the browser -------------------------------------------

    async def events(self) -> AsyncIterator[bytes]:
        self._loop = asyncio.get_running_loop()
        self._task = asyncio.create_task(self._run())
        yield _event(self._first())
        while True:
            try:
                item = await asyncio.wait_for(self._queue.get(), HEARTBEAT_SECONDS)
            except asyncio.TimeoutError:
                yield b": waiting\n\n"
                continue
            if item is None:
                return
            yield _event(item)

    def _first(self) -> Dict[str, Any]:
        return {"type": "start"}

    async def _send(self, **event: Any) -> None:
        if not self._reader_gone:
            await self._queue.put(event)


class Turn(Work):
    """``tools`` is ``api.ai_tools``: its ``specs``, ``run``, ``label``, ``Context``
    and ``proposal``; handed in because modules do not import the API."""

    def __init__(
        self, *, user_id: Optional[int], token: object, chat_id: int, title: str,
        connection: Connection, system: str, past: List[providers.Past], question: str,
        tools: Any, session: Callable[[], Any],
    ):
        self.chat_id = chat_id
        self.title = title
        self._connection = connection
        self._tools = tools
        self._session = session
        self._context = tools.Context(user_id=user_id, chat_id=chat_id)
        self._conversation = providers.conversation(
            connection, system, past, question, tools.specs()
        )
        self._text = ""
        self._looked_up: List[str] = []
        self._looked_up_chars = 0
        self._notice: Optional[str] = None
        super().__init__(user_id, token)

    def _first(self) -> Dict[str, Any]:
        return {"type": "start", "chat_id": self.chat_id, "title": self.title}

    # -- the work ------------------------------------------------------------

    async def _run(self) -> None:
        status, code = "complete", None
        try:
            try:
                if self._ending:
                    raise asyncio.CancelledError
                async with asyncio.timeout(TOTAL_SECONDS):
                    await self._answer()
                code = self._notice
            except asyncio.CancelledError:
                status = "stopped"
            except TimeoutError:
                status, code = "error", "timeout"
            except AIError as exc:
                status, code = "error", exc.code
                logger.warning(
                    "AI chat: %s (%s): %s", exc.code, self._connection.provider,
                    redact(exc.detail, self._connection.api_key),
                )
            except Exception:
                status, code = "error", "internal"
                logger.exception("AI chat: an answer failed")
            self._ending = True
            await self._save(status, code)
        except Exception:
            logger.exception("AI chat: an answer could not be saved")
            await self._send(type="error", code="internal", message=MESSAGES["internal"])
        finally:
            running.release(self.user_id, self._token)
            if not self._reader_gone:
                await self._queue.put(None)

    async def _answer(self) -> None:
        conversation = self._conversation
        async with transport.open_client(private_ok=self._connection.private_ok) as client:
            for number in range(1, MAX_ROUNDS + 2):
                fresh = bool(self._text)
                async for piece in conversation.round(client):
                    if fresh:  # a new paragraph after a look-up
                        piece, fresh = "\n\n" + piece.lstrip("\n"), False
                    if len(self._text) + len(piece) > MAX_ANSWER_CHARS:
                        raise AIError("too_large")
                    self._text += piece
                    await self._send(type="text", delta=piece)
                if conversation.ended == "refused":
                    raise AIError("refused")
                if conversation.ended == "length":
                    self._notice = "cut_off"
                    return
                if conversation.ended != "tools":
                    if not self._text.strip() and not self._context.proposals:
                        raise AIError("empty")
                    return
                if number > MAX_ROUNDS:
                    raise AIError("too_many_steps")
                results = [await self._look_up(call) for call in conversation.calls]
                if number == MAX_ROUNDS:
                    results[-1].content += "\n\nThat was the last look-up. Answer now with what you have."
                conversation.add_results(results)

    async def _look_up(self, call: ToolCall) -> ToolResult:
        label = self._tools.label(call.name)
        if call.broken:
            return ToolResult(call, "The arguments are not a JSON object.", True)
        if self._looked_up_chars >= MAX_LOOKED_UP_CHARS:
            return ToolResult(call, "No more look-ups in this answer. Answer with what you have.", True)
        await self._send(type="tool", label=label)
        if label not in self._looked_up:
            self._looked_up.append(label)
        made = len(self._context.proposals)

        def work():
            with self._session() as db:
                text, failed = self._tools.run(db, self._context, call.name, call.arguments)
                new = self._context.proposals[made:]
                return text, failed, [self._tools.proposal(db, i) for i in new]

        text, failed, new = await _finish_first(work)
        self._looked_up_chars += len(text)
        for proposal in new:
            await self._send(type="proposal", proposal=proposal)
        return ToolResult(call, text, failed)

    async def _save(self, status: str, code: Optional[str]) -> None:
        conversation = self._conversation

        def work():
            with self._session() as db:
                said_nothing = not self._text and conversation.output_tokens is None
                if status == "error" and said_nothing:
                    chats.give_back(db, self.user_id)
                return chats.answer(
                    db, self.chat_id, self._context.proposals,
                    text=self._text, status=status, error_code=code,
                    tools=self._looked_up or None, model=self._connection.model,
                    input_tokens=conversation.input_tokens,
                    output_tokens=conversation.output_tokens,
                )

        message = await asyncio.to_thread(work)
        # Before the page hears of it: its next question may come at once.
        running.release(self.user_id, self._token)
        await self._send(type="done", message=message)


async def _finish_first(work: Callable[[], Any]) -> Any:
    """Run ``work`` in a thread. A cancel waits for it: a look-up is short, and
    a proposal it stores must be known when the answer is saved."""
    job = asyncio.ensure_future(asyncio.to_thread(work))
    try:
        return await asyncio.shield(job)
    except asyncio.CancelledError:
        await asyncio.wait([job])
        raise


def _event(data: Dict[str, Any]) -> bytes:
    # Dates as FastAPI writes them; no line breaks, so one data line.
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=lambda v: v.isoformat())
    return f"data: {text}\n\n".encode()


class AnswerResponse(StreamingResponse):
    """Streams an answer, and ends it when the browser goes away."""

    def __init__(self, turn: Work):
        self._turn = turn
        super().__init__(
            turn.events(),
            media_type="text/event-stream",
            headers={
                # no-transform: a proxy that compresses would hold pieces back.
                "Cache-Control": "no-store, no-transform",
                "X-Accel-Buffering": "no",
            },
        )

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._turn.reader_left()
            if self._turn._task is None:  # gone before the first byte
                running.release(self._turn.user_id, self._turn._token)
