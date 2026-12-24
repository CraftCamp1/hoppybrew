"""A pretend AI provider on a real socket, for the AI chat tests.

It speaks the streams the providers document (Mistral's Chat Completions, Anthropic
Messages, OpenAI Responses, Chat Completions as Ollama and others send it) and plays back what a
test scripted: one reply per request, in order, the last one again after that.
Every request is kept, so a test can look at exactly what left the server.

No provider is contacted by the suite, and no key in it is real.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FAKE_KEY = "sk-fake-0123456789abcdefWXYZ"


class Reply:
    """What the fake does with one request."""

    def __init__(self, status=200, chunks=(), content_type="text/event-stream", headers=None):
        self.status = status
        self.chunks = chunks  # bytes, or a float: seconds to wait
        self.content_type = content_type
        self.headers = headers or {}


class FakeProvider:
    def __init__(self):
        self.replies = []
        self.requests = []
        self.hung_up = threading.Event()  # the client closed before the end
        self.models = [{"id": "fake-1", "object": "model"}]
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _play(self, reply):
                self.send_response(reply.status)
                self.send_header("Content-Type", reply.content_type)
                self.send_header("Connection", "close")
                for name, value in reply.headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.close_connection = True
                try:
                    for chunk in reply.chunks:
                        if isinstance(chunk, (int, float)):
                            time.sleep(chunk)
                        else:
                            self.wfile.write(chunk)
                            self.wfile.flush()
                except OSError:
                    fake.hung_up.set()

            def do_GET(self):
                fake.requests.append(("GET", self.path, dict(self.headers), None))
                if fake.models is None:
                    return self._play(Reply(404, [b"nope"], "text/plain"))
                body = json.dumps({"object": "list", "data": fake.models}).encode()
                self._play(Reply(200, [body], "application/json"))

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append(("POST", self.path, dict(self.headers), body))
                reply = fake.replies.pop(0) if len(fake.replies) > 1 else fake.replies[0]
                self._play(reply(body) if callable(reply) else reply)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}/v1"

    def says(self, *replies):
        self.replies = list(replies)

    @property
    def posts(self):
        return [body for method, _path, _headers, body in self.requests if method == "POST"]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def sse(*events, named=False):
    return [
        ((f"event: {e['type']}\n" if named else "") + f"data: {json.dumps(e)}\n\n").encode()
        for e in events
    ]


def _pieces(text, size=7):
    return [text[i:i + size] for i in range(0, len(text), size)]


# -- Chat Completions (Ollama, LM Studio, OpenRouter) -------------------------


def compatible(text="", calls=(), finish=None, usage=(100, 20), done=True):
    def chunk(delta, reason=None):
        return {
            "id": "c1", "object": "chat.completion.chunk", "model": "fake-1",
            "choices": [{"index": 0, "delta": delta, "finish_reason": reason}],
        }

    events = [chunk({"role": "assistant", "content": ""})]
    events += [chunk({"content": piece}) for piece in _pieces(text)]
    for index, (name, arguments) in enumerate(calls):
        raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
        events.append(chunk({"tool_calls": [
            {"index": index, "id": f"call_{index}", "type": "function",
             "function": {"name": name, "arguments": ""}},
        ]}))
        events += [
            chunk({"tool_calls": [{"index": index, "function": {"arguments": piece}}]})
            for piece in _pieces(raw, 40)
        ]
    events.append(chunk({}, finish or ("tool_calls" if calls else "stop")))
    if usage:
        events.append({"id": "c1", "choices": [], "usage": {
            "prompt_tokens": usage[0], "completion_tokens": usage[1],
            "total_tokens": sum(usage),
        }})
    return Reply(chunks=[b": keep-alive\n\n", *sse(*events), *([b"data: [DONE]\n\n"] if done else [])])


# -- Mistral Chat Completions --------------------------------------------------


def mistral(text="", calls=(), finish=None, usage=(100, 20), thinking=False):
    """Each call whole in one event, and the use in the event that ends it."""
    def chunk(delta, reason=None, **more):
        return {
            "id": "m1", "object": "chat.completion.chunk", "model": "fake-1", "usage": None,
            "choices": [{"index": 0, "delta": delta, "finish_reason": reason}], **more,
        }

    events = [chunk({"role": "assistant", "content": ""})]
    if thinking:
        events.append(chunk({"content": [
            {"type": "thinking", "thinking": [{"type": "text", "text": "Hm, secret."}]},
        ]}))
        events += [chunk({"content": [{"type": "text", "text": piece}]}) for piece in _pieces(text)]
    else:
        events += [chunk({"content": piece}) for piece in _pieces(text)]
    last = {"content": ""}
    if calls:
        last["tool_calls"] = [
            {"index": n, "id": f"D681Pev{n:02}",
             "function": {"name": name, "arguments": json.dumps(arguments)}}
            for n, (name, arguments) in enumerate(calls)
        ]
    events.append(chunk(last, finish or ("tool_calls" if calls else "stop"), usage={
        "prompt_tokens": usage[0], "completion_tokens": usage[1], "total_tokens": sum(usage),
    }))
    return Reply(chunks=[*sse(*events), b"data: [DONE]\n\n"])


# -- Anthropic Messages -------------------------------------------------------


def anthropic(text="", calls=(), stop=None, usage=(100, 20), thinking=False):
    events = [
        {"type": "message_start", "message": {
            "id": "msg_1", "type": "message", "role": "assistant", "content": [],
            "model": "fake-1", "stop_reason": None,
            "usage": {"input_tokens": usage[0], "cache_read_input_tokens": 5,
                      "cache_creation_input_tokens": 0, "output_tokens": 1},
        }},
        {"type": "ping"},
    ]
    blocks = []
    if thinking:
        blocks.append((
            {"type": "thinking", "thinking": "", "signature": ""},
            [{"type": "signature_delta", "signature": "c2lnbmVk"}],
        ))
    if text:
        blocks.append((
            {"type": "text", "text": ""},
            [{"type": "text_delta", "text": piece} for piece in _pieces(text)],
        ))
    for number, (name, arguments) in enumerate(calls):
        blocks.append((
            {"type": "tool_use", "id": f"toolu_{number}", "name": name, "input": {}},
            [{"type": "input_json_delta", "partial_json": piece}
             for piece in _pieces(json.dumps(arguments), 40)],
        ))
    for index, (block, deltas) in enumerate(blocks):
        events.append({"type": "content_block_start", "index": index, "content_block": block})
        events += [{"type": "content_block_delta", "index": index, "delta": d} for d in deltas]
        events.append({"type": "content_block_stop", "index": index})
    events.append({
        "type": "message_delta",
        "delta": {"stop_reason": stop or ("tool_use" if calls else "end_turn"), "stop_sequence": None},
        "usage": {"output_tokens": usage[1]},
    })
    events.append({"type": "message_stop"})
    return Reply(chunks=sse(*events, named=True))


# -- OpenAI Responses ---------------------------------------------------------


def openai(text="", calls=(), usage=(100, 20), kind="response.completed", **response):
    events = [{"type": "response.created", "response": {"id": "r1", "status": "in_progress"}}]
    items = [{"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "abc"}]
    if text:
        events += [
            {"type": "response.output_text.delta", "item_id": "m1", "output_index": 1,
             "content_index": 0, "delta": piece}
            for piece in _pieces(text)
        ]
        items.append({"type": "message", "id": "m1", "role": "assistant", "status": "completed",
                      "content": [{"type": "output_text", "text": text, "annotations": []}]})
    items += [
        {"type": "function_call", "id": f"fc_{n}", "call_id": f"call_{n}", "name": name,
         "arguments": json.dumps(arguments), "status": "completed"}
        for n, (name, arguments) in enumerate(calls)
    ]
    events += [
        {"type": "response.output_item.done", "output_index": n, "item": item}
        for n, item in enumerate(items)
    ]
    events.append({"type": kind, "response": {
        "id": "r1", "status": kind.split(".")[1], "output": items,
        "usage": {"input_tokens": usage[0], "output_tokens": usage[1], "total_tokens": sum(usage)},
        **response,
    }})
    return Reply(chunks=sse(*events, named=True))


def failure(status, error):
    return Reply(status, [json.dumps({"error": error}).encode()], "application/json")
