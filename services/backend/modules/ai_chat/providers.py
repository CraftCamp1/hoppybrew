"""The AI provider APIs, behind one small interface.

Each provider is a :class:`Conversation`: made with the standing instructions,
the earlier questions and answers and the new question, then asked for one
round at a time. A round yields the text as it arrives; afterwards the
conversation says why it ended, which tools the model wants and what it used.
The caller runs the tools and hands the results back for the next round.

Written against the providers' HTTP APIs (checked December 2026) rather than
their client libraries: each library would be one more dependency, with
its own idea of retries, redirects and logging, and all of a request has to
go through ``transport``.

- **Anthropic**: the Messages API. No sampling or thinking parameters, so the
  model's own defaults apply and every current model accepts the request.
  Within one answer the assistant's blocks go back exactly as they came,
  thinking included, as the API asks.
- **OpenAI**: the Responses API; Chat Completions does not offer tools together
  with reasoning on the current models. ``store: false``: OpenAI is asked not
  to keep the conversation, so every output item is sent back in the next round.
- **Mistral**: its own Chat Completions API, which is nearly the one below. What
  differs is in :class:`MistralConversation`. Its OpenAI-compatible address is a
  preview that may change, so it is not used.
- **OpenAI-compatible** (Ollama, LM Studio, OpenRouter, ...): Chat Completions,
  the part of it those servers have in common.

A question can carry one picture, in each API's own form for a JPEG in the
request (never a link: nothing here is served to the outside), and ask for an
answer that fits a JSON schema. The providers with a fixed address enforce
the schema; the other servers differ too much for that, so for them it is
only in the instructions. Either way the caller checks the answer.

What a provider sends is not trusted to be well formed. Anything that does not
fit ends the answer with an ``AIError``; nothing in here raises anything else.
"""

from __future__ import annotations

import base64
import json
import os.path
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx

from . import transport
from .errors import AIError, redact
from .transport import HTTPFailure

MISTRAL = "mistral"
ANTHROPIC = "anthropic"
OPENAI = "openai"
COMPATIBLE = "compatible"

#: In the order the settings show them.
LABELS = {
    MISTRAL: "Mistral",
    ANTHROPIC: "Anthropic (Claude)",
    OPENAI: "OpenAI",
    COMPATIBLE: "Local or other (OpenAI-compatible)",
}

#: What HoppyBrew suggests to somebody who has no preference (docs/ai-chat.md
#: says why), and the model filled in for it: one that uses tools and reads
#: pictures. ``-latest`` is Mistral's own name for the newest of its kind.
RECOMMENDED = MISTRAL
SUGGESTED_MODELS = {MISTRAL: "mistral-large-latest"}

MISTRAL_URL = "https://api.mistral.ai/v1"
ANTHROPIC_URL = "https://api.anthropic.com/v1"
ANTHROPIC_VERSION = "2026-10-21"
OPENAI_URL = "https://api.openai.com/v1"

#: Room for the answer and, with models that think, for that too.
MAX_OUTPUT_TOKENS = 16000
#: Less for the others: OpenRouter sets this much credit aside per request.
MAX_OUTPUT_TOKENS_COMPATIBLE = 8192

MAX_ANSWER_CHARS = 60_000
MAX_TOOL_CALLS = 8
MAX_ARGUMENT_CHARS = 100_000


@dataclass(frozen=True)
class Connection:
    """Where to ask, as whom, for what. ``repr`` leaves the key out."""

    provider: str
    base_url: str
    model: str
    api_key: Optional[str] = field(default=None, repr=False)

    @property
    def private_ok(self) -> bool:
        return self.provider == COMPATIBLE


@dataclass
class Past:
    """An earlier question or answer: text only."""

    role: str  # user | assistant
    text: str


@dataclass(frozen=True)
class Picture:
    """A JPEG to go with the question."""

    jpeg: bytes = field(repr=False)

    @property
    def base64(self) -> str:
        return base64.b64encode(self.jpeg).decode("ascii")

    @property
    def data_url(self) -> str:
        return f"data:image/jpeg;base64,{self.base64}"


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: Dict[str, Any]
    #: Set when the arguments were not a JSON object; the model is told.
    broken: bool = False


@dataclass
class ToolResult:
    call: ToolCall
    content: str
    is_error: bool = False


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: Dict[str, Any]


def _json(data: str) -> Dict[str, Any]:
    try:
        value = json.loads(data)
    except (ValueError, RecursionError) as exc:
        raise AIError("bad_answer", "An event is not JSON.") from exc
    if not isinstance(value, dict):
        raise AIError("bad_answer", "An event is not an object.")
    return value


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _count(value: Any) -> Optional[int]:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _call(call_id: str, name: str, arguments: str) -> ToolCall:
    try:
        value = json.loads(arguments or "{}")
    except (ValueError, RecursionError):
        value = None
    good = isinstance(value, dict)
    return ToolCall(call_id, name, value if good else {}, broken=not good)


def error_from(code: str, message: str, status: int = 0) -> AIError:
    """A provider's error, from its status and its own words, as one of ours."""
    words = f"{code} {message}".lower()

    def says(*parts: str) -> bool:
        return any(part in words for part in parts)

    if says("insufficient_quota", "credit_balance", "credit balance", "spend_limit", "spend limit",
            "spending limit", "usage_limit_exceeded", "billing", "insufficient credits"):
        return AIError("no_credit", message)
    if status == 401 or says("authentication_error", "invalid_api_key"):
        return AIError("bad_key", message)
    if status == 402:
        return AIError("no_credit", message)
    if says("does not support tools", "tool use", "tools is not supported", "tool choice",
            "function calling is not enabled") and status in (400, 404):
        return AIError("no_tools", message)
    if says("prompt is too long", "context_length", "context length", "maximum context", "too many tokens"):
        return AIError("too_long", message)
    if status == 404 or says("model_not_found", "not_found_error", "invalid_model", "invalid model"):
        return AIError("model_not_found", message)
    if status == 403 or says("permission_error"):
        return AIError("forbidden", message)
    if status == 413 or says("request_too_large"):
        return AIError("too_long", message)
    if says("overloaded") or status in (503, 529):
        return AIError("overloaded", message)
    if status == 429 or says("rate_limit"):
        return AIError("rate_limited", message)
    if status in (408, 504) or says("timeout"):
        return AIError("timeout", message)
    if status in (400, 422) or says("invalid_request"):
        return AIError("bad_request", message)
    return AIError("provider_error", message)


def _said(value: Any) -> str:
    """A message, or the messages in a list of what did not fit the API."""
    if isinstance(value, dict):
        return _said(value.get("detail")) or _text(value.get("msg"))
    if isinstance(value, list):
        return "; ".join(filter(None, (_text(_dict(item).get("msg")) for item in value[:5])))
    return _text(value)


def _failure(exc: HTTPFailure, api_key: Optional[str]) -> AIError:
    """The error in a response that is not 200.

    Anthropic: ``{"error": {"type", "message", "details"}}``. OpenAI and those
    like it: ``{"error": {"message", "type", "code"}}``. Mistral: the same three
    without the ``error`` around them, or ``{"detail": "..."}``, or a ``detail``
    with a list of what did not fit. Some servers answer ``{"error": "..."}``,
    or a page of HTML.
    """
    try:
        body = json.loads(exc.body or b"{}")
    except (ValueError, RecursionError):
        body = {}
    error = _dict(body).get("error")
    if isinstance(error, dict):
        details = _dict(error.get("details"))
        code = " ".join(str(v) for v in (error.get("type"), error.get("code"), details.get("error_code")) if v)
        message = _text(error.get("message"))
    else:
        body = _dict(body)
        code = " ".join(str(v) for v in (body.get("type"), body.get("code")) if v)
        message = _text(error) or _said(body.get("message")) or _said(body.get("detail"))
    return error_from(code, redact(message or f"Status {exc.status}", api_key), exc.status)


#: How servers say that a model is for text only. There is no code for it:
#: "... only supported by certain models" (OpenAI), "No endpoints found that
#: support image input" (OpenRouter), "missing data required for image input"
#: (Ollama), "you may need to provide the mmproj" (llama.cpp), "is not a
#: multimodal model" (vLLM), "is not enabled for this model" (Mistral), "unknown variant `image_url`, expected `text`".
_PICTURE_WORDS = ("image", "vision", "multimodal", "multi-modal", "mmproj")
_NOT_FOR_PICTURES = (
    "support", "not enabled", "missing data", "mmproj", "not a multi", "unknown variant", "expected", "not capable",
    "invalid content type", "at most 0",
)


def _cannot_see(error: AIError) -> bool:
    words = error.detail.lower()
    return (
        error.code in ("bad_request", "model_not_found", "provider_error")
        and any(word in words for word in _PICTURE_WORDS)
        and any(word in words for word in _NOT_FOR_PICTURES)
    )


class Conversation:
    """One question with its tool rounds. Subclasses fill in the wire format."""

    def __init__(
        self, connection: Connection, system: str, past: List[Past], question: str,
        tools: List[ToolSpec], picture: Optional[Picture] = None,
        schema: Optional[Dict[str, Any]] = None,
    ):
        self.connection = connection
        self.system = system
        self.tools = tools
        self.picture = picture
        #: The JSON schema the answer has to fit; None for text.
        self.schema = schema
        self.calls: List[ToolCall] = []
        #: Why the last round ended: stop, tools, length or refused.
        self.ended = ""
        self.input_tokens: Optional[int] = None
        self.output_tokens: Optional[int] = None
        self._start(past, question)

    # -- for the subclasses --------------------------------------------------

    def _start(self, past: List[Past], question: str) -> None:
        raise NotImplementedError

    def _events(self, client: httpx.AsyncClient) -> AsyncIterator[str]:
        raise NotImplementedError

    def _read(self, event: Dict[str, Any]) -> str:
        """Take one event in; return the text it adds to the answer."""
        raise NotImplementedError

    def _finish(self) -> None:
        """The stream is over: set ``ended`` and ``calls``, keep the turn."""
        raise NotImplementedError

    def add_results(self, results: List[ToolResult]) -> None:
        raise NotImplementedError

    # -- for the caller ------------------------------------------------------

    async def round(self, client: httpx.AsyncClient) -> AsyncIterator[str]:
        """Ask once. Yields text; then ``ended`` and ``calls`` are set."""
        self.calls, self.ended, self._done = [], "", False
        self._reset()
        try:
            events = self._events(client)
            try:
                async for data in events:
                    if data.strip() == "[DONE]":
                        self._done = True
                        break
                    text = self._read(_json(data))
                    if text:
                        yield text
            finally:
                await events.aclose()
            self._finish()
        except (HTTPFailure, AIError) as exc:
            error = _failure(exc, self.connection.api_key) if isinstance(exc, HTTPFailure) else exc
            if self.picture and _cannot_see(error):
                error = AIError("no_vision", error.detail)
            raise error from None
        if len(self.calls) > MAX_TOOL_CALLS:
            raise AIError("bad_answer", "Too many tool calls at once.")

    def _reset(self) -> None:
        raise NotImplementedError

    def _used(self, input_tokens: Optional[int], output_tokens: Optional[int]) -> None:
        if input_tokens is not None:
            self.input_tokens = (self.input_tokens or 0) + input_tokens
        if output_tokens is not None:
            self.output_tokens = (self.output_tokens or 0) + output_tokens

    def _grow(self, current: str, piece: str, limit: int = MAX_ARGUMENT_CHARS) -> str:
        if len(current) + len(piece) > limit:
            raise AIError("too_large")
        return current + piece


class AnthropicConversation(Conversation):
    def _start(self, past, question):
        self._messages = [{"role": p.role, "content": p.text} for p in past]
        content: Any = question
        if self.picture:  # the picture first, as the API's guide asks
            content = [
                {"type": "image", "source": {
                    "type": "base64", "media_type": "image/jpeg", "data": self.picture.base64,
                }},
                {"type": "text", "text": question},
            ]
        self._messages.append({"role": "user", "content": content})

    def _reset(self):
        self._blocks: Dict[int, Dict[str, Any]] = {}
        self._inputs: Dict[int, str] = {}
        self._stop: Optional[str] = None
        self._over = False
        self._usage: Dict[str, Any] = {}

    def _events(self, client):
        body: Dict[str, Any] = {
            "model": self.connection.model,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "system": self.system,
            "messages": self._messages,
            "stream": True,
        }
        if self.tools:
            body["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.parameters}
                for t in self.tools
            ]
            # The instructions, the tools and the rounds before this one are
            # the same bytes every time: read them from the cache.
            body["cache_control"] = {"type": "ephemeral"}
        if self.schema:
            body["output_config"] = {"format": {"type": "json_schema", "schema": self.schema}}
        return transport.post_events(
            client, f"{self.connection.base_url}/messages", anthropic_headers(self.connection), body
        )

    def _read(self, event):
        kind = event.get("type")
        if kind == "message_start":
            self._usage.update(_dict(_dict(event.get("message")).get("usage")))
        elif kind == "content_block_start":
            index = _count(event.get("index"))
            if index is None or index > 200:
                raise AIError("bad_answer", "A block without a place.")
            self._blocks[index] = dict(_dict(event.get("content_block")))
            return _text(self._blocks[index].get("text"))
        elif kind == "content_block_delta":
            block = self._blocks.get(event.get("index"))  # type: ignore[arg-type]
            if block is None:
                raise AIError("bad_answer", "A piece of a block that never started.")
            return self._delta(event["index"], block, _dict(event.get("delta")))
        elif kind == "message_delta":
            self._usage.update(_dict(event.get("usage")))
            self._stop = _text(_dict(event.get("delta")).get("stop_reason")) or self._stop
        elif kind == "message_stop":
            self._over = True
        elif kind == "error":
            error = _dict(event.get("error"))
            raise error_from(
                _text(error.get("type")), redact(error.get("message"), self.connection.api_key)
            )
        # ping, content_block_stop and whatever is added later: nothing to do.
        return ""

    def _delta(self, index, block, delta):
        kind = delta.get("type")
        if kind == "text_delta":
            piece = _text(delta.get("text"))
            block["text"] = self._grow(_text(block.get("text")), piece, MAX_ANSWER_CHARS)
            return piece
        if kind == "input_json_delta":
            self._inputs[index] = self._grow(
                self._inputs.get(index, ""), _text(delta.get("partial_json"))
            )
        elif kind == "thinking_delta":
            block["thinking"] = self._grow(
                _text(block.get("thinking")), _text(delta.get("thinking")), 1_000_000
            )
        elif kind == "signature_delta":
            block["signature"] = self._grow(
                _text(block.get("signature")), _text(delta.get("signature")), 1_000_000
            )
        return ""

    def _finish(self):
        if not self._over and not self._stop:
            raise AIError("interrupted")
        usage = self._usage
        read = [
            _count(usage.get(key))
            for key in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
        ]
        known = [count for count in read if count is not None]
        self._used(sum(known) if known else None, _count(usage.get("output_tokens")))
        if self._stop == "refusal":
            self.ended = "refused"
            return
        if self._stop in ("max_tokens", "model_context_window_exceeded"):
            self.ended = "length"
            return
        if self._stop != "tool_use":
            self.ended = "stop"
            return
        content = []
        for index in sorted(self._blocks):
            block = self._blocks[index]
            if block.get("type") == "tool_use":
                call = _call(
                    _text(block.get("id")), _text(block.get("name")),
                    self._inputs.get(index) or json.dumps(_dict(block.get("input"))),
                )
                self.calls.append(call)
                block = {"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments}
            elif block.get("type") == "text" and not block.get("text"):
                continue  # the API refuses an empty text block
            content.append(block)
        self.ended = "tools" if self.calls else "stop"
        self._messages.append({"role": "assistant", "content": content})

    def add_results(self, results):
        self._messages.append({
            "role": "user",
            "content": [
                {
                    "type": "tool_result", "tool_use_id": r.call.id, "content": r.content,
                    **({"is_error": True} if r.is_error else {}),
                }
                for r in results
            ],
        })


class OpenAIConversation(Conversation):
    def _start(self, past, question):
        self._input: List[Dict[str, Any]] = [{"role": p.role, "content": p.text} for p in past]
        content: Any = question
        if self.picture:
            content = [
                {"type": "input_image", "image_url": self.picture.data_url, "detail": "high"},
                {"type": "input_text", "text": question},
            ]
        self._input.append({"role": "user", "content": content})

    def _reset(self):
        self._items: List[Dict[str, Any]] = []
        self._length = 0
        self._final: Optional[Dict[str, Any]] = None
        self._refused = False

    def _events(self, client):
        body: Dict[str, Any] = {
            "model": self.connection.model,
            "instructions": self.system,
            "input": self._input,
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "stream": True,
            "store": False,
        }
        if self.tools:
            body["tools"] = [
                {
                    "type": "function", "name": t.name, "description": t.description,
                    "parameters": t.parameters, "strict": False,
                }
                for t in self.tools
            ]
        if self.schema:
            body["text"] = {"format": {
                "type": "json_schema", "name": "answer", "strict": True, "schema": self.schema,
            }}
        return transport.post_events(
            client, f"{self.connection.base_url}/responses", bearer_headers(self.connection), body
        )

    def _read(self, event):
        kind = event.get("type")
        if kind == "response.output_text.delta":
            piece = _text(event.get("delta"))
            self._length += len(piece)
            if self._length > MAX_ANSWER_CHARS:
                raise AIError("too_large")
            return piece
        if kind == "response.refusal.delta":
            self._refused = True
        elif kind == "response.output_item.done":
            self._items.append(_dict(event.get("item")))
            if len(self._items) > 200:
                raise AIError("too_large")
        elif kind in ("response.completed", "response.incomplete", "response.failed"):
            self._final = _dict(event.get("response"))
            self._final["_kind"] = kind
        elif kind == "error":
            raise error_from(
                _text(event.get("code")), redact(event.get("message"), self.connection.api_key)
            )
        return ""

    def _finish(self):
        if self._final is None:
            raise AIError("interrupted")
        usage = _dict(self._final.get("usage"))
        self._used(_count(usage.get("input_tokens")), _count(usage.get("output_tokens")))
        if self._final["_kind"] == "response.failed":
            error = _dict(self._final.get("error"))
            raise error_from(
                _text(error.get("code")), redact(error.get("message"), self.connection.api_key)
            )
        if self._final["_kind"] == "response.incomplete":
            reason = _dict(self._final.get("incomplete_details")).get("reason")
            self.ended = "refused" if reason == "content_filter" else "length"
            return
        self._input.extend(self._items)
        for item in self._items:
            if item.get("type") == "function_call":
                arguments = _text(item.get("arguments"))
                if len(arguments) > MAX_ARGUMENT_CHARS:
                    raise AIError("too_large")
                self.calls.append(_call(_text(item.get("call_id")), _text(item.get("name")), arguments))
        self.ended = "tools" if self.calls else "refused" if self._refused else "stop"

    def add_results(self, results):
        self._input.extend(
            {"type": "function_call_output", "call_id": r.call.id, "output": r.content}
            for r in results
        )


class CompatibleConversation(Conversation):
    def _start(self, past, question):
        self._messages: List[Dict[str, Any]] = [{"role": "system", "content": self.system}]
        self._messages += [{"role": p.role, "content": p.text} for p in past]
        content: Any = question
        if self.picture:
            content = [
                {"type": "image_url", "image_url": {"url": self.picture.data_url}},
                {"type": "text", "text": question},
            ]
        self._messages.append({"role": "user", "content": content})

    def _reset(self):
        self._answer = ""
        self._parts: Dict[int, Dict[str, str]] = {}
        self._stop: Optional[str] = None
        self._usage: Dict[str, Any] = {}

    def _events(self, client):
        body: Dict[str, Any] = {
            "model": self.connection.model,
            "messages": self._messages,
            "max_tokens": MAX_OUTPUT_TOKENS_COMPATIBLE,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if self.tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name, "description": t.description, "parameters": t.parameters,
                    },
                }
                for t in self.tools
            ]
        self._adapt(body)
        return transport.post_events(
            client, f"{self.connection.base_url}/chat/completions", bearer_headers(self.connection),
            body,
        )

    def _adapt(self, body: Dict[str, Any]) -> None:
        """For a provider whose request differs a little."""

    def _piece(self, content: Any) -> str:
        """The text in one ``delta.content``."""
        return _text(content)

    def _read(self, event):
        if event.get("error"):
            error = event["error"]
            message = error.get("message") if isinstance(error, dict) else error
            code = _dict(error).get("code")
            raise error_from(
                str(code or ""), redact(message, self.connection.api_key),
                code if isinstance(code, int) else 0,
            )
        if isinstance(event.get("usage"), dict):
            self._usage = event["usage"]
        choices = _list(event.get("choices"))
        if not choices:
            return ""
        choice = _dict(choices[0])
        self._stop = _text(choice.get("finish_reason")) or self._stop
        delta = _dict(choice.get("delta"))
        for position, part in enumerate(_list(delta.get("tool_calls"))):
            self._tool_part(position, _dict(part))
        piece = self._piece(delta.get("content"))
        self._answer = self._grow(self._answer, piece, MAX_ANSWER_CHARS)
        return piece

    def _tool_part(self, position, part):
        # Pieces of one call share an index; a server that leaves it out sends
        # each call whole.
        index = _count(part.get("index"))
        if index is None:
            index = position + len(self._parts)
        if index not in self._parts and len(self._parts) >= MAX_TOOL_CALLS:
            raise AIError("bad_answer", "Too many tool calls at once.")
        call = self._parts.setdefault(index, {"id": "", "name": "", "arguments": ""})
        function = _dict(part.get("function"))
        call["id"] = call["id"] or _text(part.get("id"))
        call["name"] = call["name"] or _text(function.get("name"))
        arguments = function.get("arguments")
        if isinstance(arguments, dict):  # against the format, but seen
            arguments = json.dumps(arguments)
        call["arguments"] = self._grow(call["arguments"], _text(arguments))

    def _finish(self):
        self._used(
            _count(self._usage.get("prompt_tokens")), _count(self._usage.get("completion_tokens"))
        )
        # Some servers give no reason, only the closing [DONE].
        if self._stop is None and not self._done:
            raise AIError("interrupted")
        if self._stop == "error":
            raise AIError("provider_error")
        if self._stop == "content_filter":
            self.ended = "refused"
            return
        if self._stop in ("length", "model_length"):
            self.ended = "length"
            return
        for index in sorted(self._parts):
            part = self._parts[index]
            self.calls.append(_call(part["id"] or f"call_{index}", part["name"], part["arguments"]))
        self.ended = "tools" if self.calls else "stop"
        if self.calls:
            self._messages.append({
                "role": "assistant",
                "content": self._answer,
                "tool_calls": [
                    {
                        "id": c.id, "type": "function",
                        "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
                    }
                    for c in self.calls
                ],
            })

    def add_results(self, results):
        self._messages.extend(
            {"role": "tool", "tool_call_id": r.call.id, "content": r.content} for r in results
        )


class MistralConversation(CompatibleConversation):
    """Mistral's Chat Completions, where it is not like the others.

    ``stream_options`` is not one of its parameters: the use is always in the
    last event. An answer can come as a list of chunks, of which only the text
    is for the reader. A tool's result names the tool. It can hold the answer
    to a JSON schema.
    """

    def _adapt(self, body):
        del body["stream_options"]
        body["max_tokens"] = MAX_OUTPUT_TOKENS
        if self.schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "answer", "strict": True, "schema": self.schema,
            }}

    def _piece(self, content):
        if isinstance(content, list):
            return "".join(
                _text(_dict(chunk).get("text"))
                for chunk in content if _dict(chunk).get("type") == "text"
            )
        return _text(content)

    def add_results(self, results):
        self._messages.extend(
            {"role": "tool", "tool_call_id": r.call.id, "name": r.call.name, "content": r.content}
            for r in results
        )


CONVERSATIONS = {
    MISTRAL: MistralConversation,
    ANTHROPIC: AnthropicConversation,
    OPENAI: OpenAIConversation,
    COMPATIBLE: CompatibleConversation,
}


def conversation(
    connection: Connection, system: str, past: List[Past], question: str, tools: List[ToolSpec],
    picture: Optional[Picture] = None, schema: Optional[Dict[str, Any]] = None,
) -> Conversation:
    return CONVERSATIONS[connection.provider](
        connection, system, past, question, tools, picture, schema
    )


def anthropic_headers(connection: Connection) -> Dict[str, str]:
    return {"x-api-key": connection.api_key or "", "anthropic-version": ANTHROPIC_VERSION}


def bearer_headers(connection: Connection) -> Dict[str, str]:
    # A server at home usually has no key; it then gets no header at all.
    return {"Authorization": f"Bearer {connection.api_key}"} if connection.api_key else {}


#: OpenAI lists every model it has. These cannot hold a conversation; the box
#: takes any name, so a wrong guess here hides nothing for good.
_NOT_FOR_CHAT = (
    "embedding", "whisper", "tts", "dall-e", "image", "moderation", "realtime", "transcribe",
    "audio", "sora", "davinci", "babbage", "instruct",
)


def _mistral_model(row: Dict[str, Any], model_id: str) -> Optional[Dict[str, Any]]:
    """One of Mistral's models as a choice; None: it is not for this chat.

    Mistral lists a model once for each of its names. They become one choice,
    under the name that moves along with new versions (``-latest``) if it has one.
    """
    can = _dict(row.get("capabilities"))
    if can.get("completion_chat") is False or can.get("function_calling") is False:
        return None
    if can.get("completion_fim") is True or can.get("audio") is True:  # for code, for sound
        return None
    own = _text(row.get("name")) or model_id
    aliases = [a for a in _list(row.get("aliases"))[:20] if _text(a) and len(a) <= 200]
    names = sorted({model_id, *aliases})
    # "magistral-small-latest" is also a name of Mistral Small: the most alike is its own.
    latest = [name for name in names if name.endswith("-latest")]
    if latest:
        chosen = max(latest, key=lambda name: len(os.path.commonprefix([name, own])))
    else:
        chosen = own if own in names else min(names, key=len)
    notes = ["reads pictures"] if can.get("vision") is True else []
    if row.get("deprecation"):
        notes.append("being retired")
    return {"id": chosen, "name": chosen, "aliases": [n for n in names if n != chosen], "notes": notes}


def _released(row: Dict[str, Any], provider: str) -> Optional[date]:
    """When the model came out. Mistral's ``created`` is the time of asking, and
    on a server at home it is often when the model was downloaded."""
    try:
        if provider == OPENAI:
            return datetime.fromtimestamp(row["created"], tz=timezone.utc).date()
        if provider in (MISTRAL, ANTHROPIC):
            value = row["released_at" if provider == MISTRAL else "created_at"]
            return date.fromisoformat(value[:10])
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        pass
    return None


async def list_models(connection: Connection) -> List[Dict[str, Any]]:
    """The provider's own list, each model once: ``id``, ``name``, its other
    names in ``aliases``, ``released`` and ``recommended``. What HoppyBrew
    suggests comes first, then the newest; without dates, by id."""
    anthropic = connection.provider == ANTHROPIC
    headers = anthropic_headers(connection) if anthropic else bearer_headers(connection)
    try:
        async with transport.open_client(private_ok=connection.private_ok) as client:
            raw = await transport.get_json_bytes(
                client, f"{connection.base_url}/models", headers,
                {"limit": "1000"} if anthropic else None,
            )
    except HTTPFailure as exc:
        raise _failure(exc, connection.api_key) from None
    try:
        body = json.loads(raw)
        rows = body if isinstance(body, list) else _list(_dict(body).get("data"))
    except (ValueError, RecursionError) as exc:
        raise AIError("bad_answer", "The list of models is not JSON.") from exc
    suggested = SUGGESTED_MODELS.get(connection.provider)
    models: Dict[str, Dict[str, Any]] = {}
    for row in rows[:5000]:
        model_id = _text(_dict(row).get("id"))
        if not model_id or len(model_id) > 200:
            continue
        if connection.provider == OPENAI and any(word in model_id for word in _NOT_FOR_CHAT):
            continue
        notes: List[str] = []
        if connection.provider == MISTRAL:
            model = _mistral_model(row, model_id)
            if model is None:
                continue
            notes = model.pop("notes")
        else:
            name = _text(row.get("display_name")) or _text(row.get("name")) or model_id
            model = {"id": model_id, "name": name[:200], "aliases": []}
        released = _released(row, connection.provider)
        if released:
            notes.insert(0, f"{released:%b %Y}")
        if notes:
            model["name"] += f" ({', '.join(notes)})"
        model["released"] = released
        model["recommended"] = suggested is not None and suggested in (model["id"], *model["aliases"])
        models.setdefault(model["id"], model)
    return sorted(models.values(), key=lambda m: (
        not m["recommended"], -(m["released"].toordinal() if m["released"] else 0), m["id"],
    ))
