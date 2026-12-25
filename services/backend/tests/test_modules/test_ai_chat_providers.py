"""The provider adapters and the transport under them (docs/ai-chat.md)."""

import asyncio
import json

import pytest

from modules.ai_chat import providers, transport
from modules.ai_chat.errors import AIError, redact
from modules.ai_chat.providers import (
    ANTHROPIC, COMPATIBLE, MISTRAL, OPENAI, Connection, Past, ToolResult, ToolSpec,
)
from tests import ai_fakes
from tests.ai_fakes import FAKE_KEY, FakeProvider, Reply, sse

TOOL = ToolSpec("look", "Looks.", {"type": "object", "properties": {"id": {"type": "integer"}}})
FAKES = {
    ANTHROPIC: ai_fakes.anthropic, OPENAI: ai_fakes.openai, COMPATIBLE: ai_fakes.compatible,
    MISTRAL: ai_fakes.mistral,
}


@pytest.fixture
def fake():
    provider = FakeProvider()
    yield provider
    provider.close()


def conversation(fake, provider=COMPATIBLE, past=(), key=FAKE_KEY):
    connection = Connection(provider, fake.url, "fake-1", key)
    return providers.conversation(connection, "Be brief.", list(past), "Hello?", [TOOL])


def run_round(talk):
    async def go():
        async with transport.open_client(private_ok=True) as client:
            return [piece async for piece in talk.round(client)]

    return asyncio.run(go())


def fails(talk):
    with pytest.raises(AIError) as caught:
        run_round(talk)
    return caught.value


# ---------------------------------------------------------------------------
# The same conversation with each provider
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("provider", list(FAKES))
def test_an_answer_arrives_in_pieces_and_is_counted(fake, provider):
    fake.says(FAKES[provider]("Hop later, not more."))
    talk = conversation(fake, provider)
    pieces = run_round(talk)
    assert len(pieces) > 1 and "".join(pieces) == "Hop later, not more."
    assert talk.ended == "stop" and talk.calls == []
    # Anthropic counts what came from its cache apart; it is input all the same.
    assert talk.input_tokens == (105 if provider == ANTHROPIC else 100)
    assert talk.output_tokens == 20


@pytest.mark.parametrize("provider", list(FAKES))
def test_a_tool_round_goes_back_as_the_provider_wants_it(fake, provider):
    fake.says(
        FAKES[provider]("Let me look.", [("look", {"id": 3}), ("look", {"id": 4})]),
        FAKES[provider]("Found it."),
    )
    talk = conversation(fake, provider, past=[Past("user", "Before"), Past("assistant", "Yes")])
    run_round(talk)
    assert talk.ended == "tools"
    assert [(c.name, c.arguments, c.broken) for c in talk.calls] == [
        ("look", {"id": 3}, False), ("look", {"id": 4}, False)
    ]
    talk.add_results([ToolResult(talk.calls[0], "three"), ToolResult(talk.calls[1], "no", True)])
    assert "".join(run_round(talk)) == "Found it."
    assert talk.output_tokens == 40

    first, second = fake.posts
    sent = json.dumps(second)
    assert "Be brief." in sent and "Before" in sent and "three" in sent and "tool_choice" not in sent
    assert first["stream"] is True and first["model"] == "fake-1"
    if provider == ANTHROPIC:
        assert [m["role"] for m in second["messages"]] == ["user", "assistant", "user", "assistant", "user"]
        results = second["messages"][-1]["content"]
        assert [r["tool_use_id"] for r in results] == ["toolu_0", "toolu_1"]
        assert "is_error" not in results[0] and results[1]["is_error"] is True
        assert not {"temperature", "top_p", "top_k", "thinking"} & set(first)
    elif provider == OPENAI:
        assert first["store"] is False
        assert [i["type"] for i in second["input"][3:]] == [
            "reasoning", "message", "function_call", "function_call",
            "function_call_output", "function_call_output",
        ]
    elif provider == MISTRAL:
        assert "stream_options" not in first and first["max_tokens"] == providers.MAX_OUTPUT_TOKENS
        assert second["messages"][-1] == {
            "role": "tool", "tool_call_id": "D681Pev01", "name": "look", "content": "no"}
        assert [c["id"] for c in second["messages"][-3]["tool_calls"]] == ["D681Pev00", "D681Pev01"]
    else:
        assert first["stream_options"] == {"include_usage": True}
        assert second["messages"][-1] == {"role": "tool", "tool_call_id": "call_1", "content": "no"}
        assert second["messages"][-3]["tool_calls"][0]["function"]["name"] == "look"


def test_thinking_goes_back_unchanged(fake):
    fake.says(ai_fakes.anthropic("Hm.", [("look", {})], thinking=True), ai_fakes.anthropic("Ok."))
    talk = conversation(fake, ANTHROPIC)
    run_round(talk)
    talk.add_results([ToolResult(talk.calls[0], "x")])
    run_round(talk)
    assert fake.posts[1]["messages"][1]["content"][0] == {
        "type": "thinking", "thinking": "", "signature": "c2lnbmVk"
    }


@pytest.mark.parametrize("provider,reply,ended", [
    (ANTHROPIC, ai_fakes.anthropic("Half", stop="max_tokens"), "length"),
    (ANTHROPIC, ai_fakes.anthropic("", stop="refusal"), "refused"),
    (OPENAI, ai_fakes.openai("Half", kind="response.incomplete",
                             incomplete_details={"reason": "max_output_tokens"}), "length"),
    (COMPATIBLE, ai_fakes.compatible("Half", finish="length"), "length"),
    (COMPATIBLE, ai_fakes.compatible("", finish="content_filter"), "refused"),
    (MISTRAL, ai_fakes.mistral("Half", finish="length"), "length"),
    (MISTRAL, ai_fakes.mistral("Half", finish="model_length"), "length"),
])
def test_other_endings(fake, provider, reply, ended):
    fake.says(reply)
    talk = conversation(fake, provider)
    run_round(talk)
    assert talk.ended == ended and talk.calls == []


def test_headers(fake):
    for provider in FAKES:
        fake.says(FAKES[provider]("Ok"))
        run_round(conversation(fake, provider))
    fake.says(ai_fakes.compatible("Ok"))
    run_round(conversation(fake, COMPATIBLE, key=None))
    anthropic, openai, local, mistral, keyless = [
        {k.lower(): v for k, v in headers.items()} for _m, _p, headers, _b in fake.requests
    ]
    assert anthropic["x-api-key"] == FAKE_KEY and anthropic["anthropic-version"] == "2026-10-21"
    assert "authorization" not in anthropic
    assert openai["authorization"] == local["authorization"] == mistral["authorization"] \
        == f"Bearer {FAKE_KEY}"
    assert "authorization" not in keyless
    assert [p for _m, p, _h, _b in fake.requests] == [
        "/v1/messages", "/v1/responses", *["/v1/chat/completions"] * 3
    ]


# ---------------------------------------------------------------------------
# Refusals and errors
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("provider,status,error,code", [
    (ANTHROPIC, 401, {"type": "authentication_error", "message": "invalid x-api-key"}, "bad_key"),
    (ANTHROPIC, 400, {"type": "invalid_request_error", "message": "Your credit balance is too low"}, "no_credit"),
    (ANTHROPIC, 404, {"type": "not_found_error", "message": "model: nope"}, "model_not_found"),
    (ANTHROPIC, 429, {"type": "rate_limit_error", "message": "slow down"}, "rate_limited"),
    (ANTHROPIC, 529, {"type": "overloaded_error", "message": "Overloaded"}, "overloaded"),
    (ANTHROPIC, 400, {"type": "invalid_request_error", "message": "prompt is too long: 9 > 8"}, "too_long"),
    (OPENAI, 401, {"code": "invalid_api_key", "message": "Incorrect API key"}, "bad_key"),
    (OPENAI, 429, {"code": "insufficient_quota", "message": "You exceeded your quota"}, "no_credit"),
    (OPENAI, 404, {"code": "model_not_found", "message": "no such model"}, "model_not_found"),
    (OPENAI, 500, {"message": "oops"}, "provider_error"),
    (COMPATIBLE, 404, {"message": "model 'x' not found"}, "model_not_found"),
    (COMPATIBLE, 400, {"message": "x does not support tools"}, "no_tools"),
    (COMPATIBLE, 402, {"code": 402, "message": "Insufficient credits"}, "no_credit"),
    (COMPATIBLE, 400, "just words", "bad_request"),
])
def test_an_error_in_words_a_brewer_can_use(fake, provider, status, error, code):
    fake.says(ai_fakes.failure(status, error))
    problem = fails(conversation(fake, provider))
    assert problem.code == code
    assert str(problem) == providers.AIError(code).message


@pytest.mark.parametrize("provider,event", [
    (ANTHROPIC, {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}),
    (OPENAI, {"type": "error", "code": "overloaded", "message": "Overloaded"}),
    (COMPATIBLE, {"error": {"code": 503, "message": "Overloaded"}}),
])
def test_an_error_in_the_middle_of_a_stream(fake, provider, event):
    fake.says(Reply(chunks=sse(event)))
    assert fails(conversation(fake, provider)).code == "overloaded"


def test_a_key_in_a_providers_error_is_taken_out(fake):
    fake.says(ai_fakes.failure(401, {"message": f"Bad key {FAKE_KEY}. Also sk-proj-abcdef123456"}))
    problem = fails(conversation(fake))
    assert "fake-0123" not in problem.detail and "abcdef123456" not in problem.detail
    assert redact("Authorization: Bearer hunter22 x", "hunter22") == "Authorization: Bearer [key] x"
    assert FAKE_KEY not in repr(Connection(OPENAI, "u", "m", FAKE_KEY))


# ---------------------------------------------------------------------------
# A provider that misbehaves
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("provider", list(FAKES))
@pytest.mark.parametrize("chunks,code", [
    ([b"data: {not json\n\n"], "bad_answer"),
    ([b"data: [1, 2]\n\n"], "bad_answer"),
    ([b"data: " + b"[" * 200_000 + b"\n\n"], "bad_answer"),
    ([b"<html>hello</html>"], "interrupted"),
    ([], "interrupted"),
    ([b"data: " + b"x" * 700_000, b"x" * 700_000], "too_large"),
    ([b"data: {\"a\":\n" * 200_000], "too_large"),
])
def test_nonsense_is_an_error_and_not_a_crash(fake, provider, chunks, code):
    fake.says(Reply(chunks=chunks))
    assert fails(conversation(fake, provider)).code == code


def test_a_stream_that_stops_half_way(fake):
    fake.says(Reply(chunks=ai_fakes.compatible("Half an answer").chunks[:3]))
    assert fails(conversation(fake)).code == "interrupted"
    fake.says(Reply(chunks=ai_fakes.anthropic("Half an answer").chunks[:5]))
    assert fails(conversation(fake, ANTHROPIC)).code == "interrupted"


def test_an_endless_stream_is_cut_off(fake):
    def endless(_body):
        piece = sse({"choices": [{"delta": {"content": "blah " * 200}}]})[0]
        return Reply(chunks=(piece for _ in iter(int, 1)))

    fake.says(endless)
    assert fails(conversation(fake)).code == "too_large"
    assert fake.hung_up.wait(5)


def test_an_endless_stream_of_nothing_is_cut_off(fake, monkeypatch):
    monkeypatch.setattr(transport, "MAX_RESPONSE_BYTES", 200_000)
    fake.says(lambda _b: Reply(chunks=(b": ping\n\n" * 100 for _ in iter(int, 1))))
    assert fails(conversation(fake)).code == "too_large"


def test_silence_is_a_timeout(fake, monkeypatch):
    monkeypatch.setattr(transport, "READ_SECONDS", 0.3)
    fake.says(Reply(chunks=[sse({"choices": []})[0], 2.0]))
    assert fails(conversation(fake)).code == "timeout"


def test_too_many_calls_and_broken_arguments(fake):
    fake.says(ai_fakes.compatible(calls=[("look", {})] * 9))
    assert fails(conversation(fake)).code == "bad_answer"
    fake.says(ai_fakes.compatible(calls=[("look", "{oops")]))
    talk = conversation(fake)
    run_round(talk)
    assert talk.calls[0].broken and talk.calls[0].arguments == {}


def test_a_compressed_answer_is_not_unpacked(fake):
    fake.says(Reply(chunks=[b"\x1f\x8b"], headers={"Content-Encoding": "gzip"}))
    assert fails(conversation(fake)).code == "bad_answer"


# ---------------------------------------------------------------------------
# Where a request may go
# ---------------------------------------------------------------------------


def test_a_redirect_is_not_followed(fake):
    other = FakeProvider()
    fake.says(Reply(307, [], headers={"Location": f"{other.url}/chat/completions"}))
    problem = fails(conversation(fake))
    assert problem.code == "bad_answer" and "redirect" in problem.detail
    assert other.requests == []
    other.close()


@pytest.mark.parametrize("address,private_ok,https,allowed", [
    # The two fixed providers: public addresses, over TLS.
    ("160.79.104.10", False, True, True),
    ("160.79.104.10", False, False, False),
    ("192.168.1.20", False, True, False),
    ("127.0.0.1", False, True, False),
    # An address an admin entered: home, VPN and this machine too.
    ("192.168.1.20", True, False, True),
    ("10.1.2.3", True, False, True),
    ("172.17.0.1", True, False, True),
    ("100.101.102.103", True, False, True),
    ("127.0.0.1", True, False, True),
    ("::1", True, False, True),
    ("fd12:3456::1", True, False, True),
    ("::ffff:192.168.1.20", True, False, True),
    # The internet only over TLS.
    ("160.79.104.10", True, False, False),
    ("160.79.104.10", True, True, True),
    # Never: metadata, link-local, multicast, unspecified, however written.
    ("169.254.169.254", True, False, False),
    ("169.254.1.1", True, True, False),
    ("::ffff:169.254.169.254", True, False, False),
    ("64:ff9b::a9fe:a9fe", True, True, False),
    ("fe80::1", True, False, False),
    ("fe80::1%eth0", True, False, False),
    ("fd00:ec2::254", True, False, False),
    ("100.100.100.200", True, False, False),
    ("168.63.129.16", True, True, False),
    ("0.0.0.0", True, False, False),
    ("::", True, False, False),
    ("224.0.0.1", True, False, False),
    ("255.255.255.255", True, False, False),
    ("not an address", True, True, False),
])
def test_which_addresses_are_allowed(address, private_ok, https, allowed):
    assert transport.address_allowed(address, private_ok=private_ok, https=https) is allowed


def test_the_name_is_looked_up_once_and_every_answer_is_checked(fake, monkeypatch):
    """A name that resolves to the metadata service is refused, also as one of
    several addresses, and the connection goes to the address that was checked."""
    answers = [["169.254.169.254"], ["127.0.0.1", "169.254.169.254"], ["127.0.0.1"]]
    asked = []

    async def getaddrinfo(self, host, port, **_kwargs):
        asked.append(host)
        return [(2, 1, 6, "", (ip, port)) for ip in answers[len(asked) - 1]]

    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", getaddrinfo)
    fake.says(ai_fakes.compatible("Ok"))
    fake.url = f"http://ai.example:{fake.port}/v1"
    assert fails(conversation(fake)).code == "address_refused"
    assert fails(conversation(fake)).code == "address_refused"
    assert fake.requests == []
    assert "".join(run_round(conversation(fake))) == "Ok"
    assert asked == ["ai.example"] * 3
    assert fake.requests[0][2]["Host"] == f"ai.example:{fake.port}"


def test_a_fixed_provider_never_reaches_a_private_address(fake):
    connection = Connection(OPENAI, fake.url, "m", FAKE_KEY)
    assert connection.private_ok is False
    with pytest.raises(AIError) as caught:
        asyncio.run(providers.list_models(connection))
    assert caught.value.code == "address_refused" and fake.requests == []


def test_nobody_there():
    closed = FakeProvider()
    closed.close()
    assert fails(conversation(closed)).code == "unreachable"


@pytest.mark.parametrize("typed,kept", [
    ("http://server:11434", "http://server:11434/v1"),
    (" http://Server:11434/ ", "http://server:11434/v1"),
    ("http://server:11434/v1/", "http://server:11434/v1"),
    ("http://server:11434/v1/chat/completions", "http://server:11434/v1"),
    ("https://openrouter.ai/api/v1", "https://openrouter.ai/api/v1"),
    ("https://x.example:443/api", "https://x.example/api"),
    ("http://[fd00::1]:8080", "http://[fd00::1]:8080/v1"),
])
def test_an_address_is_tidied(typed, kept):
    assert transport.clean_base_url(typed) == kept


@pytest.mark.parametrize("typed", [
    "", "server:11434", "ftp://x", "file:///etc/passwd", "http://", "http://user:pw@x",
    "http://x/?key=1", "http://x/#a", "http://x:99999", "http://a b", "http://x\n/y",
])
def test_an_address_that_is_refused(typed):
    with pytest.raises(ValueError):
        transport.clean_base_url(typed)


# ---------------------------------------------------------------------------
# The list of models
# ---------------------------------------------------------------------------


def test_models(fake):
    fake.models = [{"id": "b"}, {"id": "a", "name": "Model A"}, {"id": 3}, "x", {"id": "y" * 500}]
    listed = asyncio.run(providers.list_models(Connection(COMPATIBLE, fake.url, "", None)))
    assert [(m["id"], m["name"]) for m in listed] == [("a", "Model A"), ("b", "b")]
    fake.models = None
    with pytest.raises(AIError):
        asyncio.run(providers.list_models(Connection(COMPATIBLE, fake.url, "", None)))


# ---------------------------------------------------------------------------
# With a picture
# ---------------------------------------------------------------------------


def about_a_picture(fake, provider=COMPATIBLE):
    return providers.conversation(
        Connection(provider, fake.url, "fake-1", FAKE_KEY), "Read.", [], "What is it?", [],
        providers.Picture(b"\xff\xd8jpeg"), {"type": "object"},
    )


@pytest.mark.parametrize("status, error", [
    (400, {"message": "Invalid content type. image_url is only supported by certain models."}),
    (404, {"message": "No endpoints found that support image input", "code": 404}),
    (500, {"message": "this model is missing data required for image input"}),
    (500, {"message": "image input is not supported - hint: you may need to provide the mmproj"}),
    (400, {"message": "fake-1 is not a multimodal model"}),
    (422, {"message": "unknown variant `image_url`, expected `text`"}),
    (400, "Model does not support images. Please use a model that does."),
])
def test_a_model_for_text_only_is_told_apart(fake, status, error):
    fake.says(ai_fakes.failure(status, error))
    assert fails(about_a_picture(fake)).code == "no_vision"
    # Without a picture the same words mean something else.
    assert fails(conversation(fake)).code != "no_vision"


@pytest.mark.parametrize("status, message, code", [
    (401, "This key does not support images", "bad_key"),
    (429, "Too many images, slow down", "rate_limited"),
    (400, "Something else", "bad_request"),
    (404, "model not found", "model_not_found"),
    (402, "insufficient credits for image input", "no_credit"),
])
def test_other_refusals_keep_their_meaning(fake, status, message, code):
    fake.says(ai_fakes.failure(status, {"message": message}))
    assert fails(about_a_picture(fake)).code == code


def test_a_refusal_in_the_stream_and_one_without_an_error_object(fake):
    fake.says(Reply(chunks=sse({"error": {"message": "model does not support image input"}})))
    assert fails(about_a_picture(fake)).code == "no_vision"
    fake.says(Reply(400, [b'{"object": "error", "message": "fake-1 is not a multimodal model"}'],
                    "application/json"))
    assert fails(about_a_picture(fake)).code == "no_vision"


# ---------------------------------------------------------------------------
# Mistral, where it is not like the others
# ---------------------------------------------------------------------------


def test_mistral_thinking_is_not_part_of_the_answer(fake):
    fake.says(ai_fakes.mistral("Hop later.", thinking=True))
    assert "".join(run_round(conversation(fake, MISTRAL))) == "Hop later."


@pytest.mark.parametrize("status, body, code, detail", [
    (401, {"detail": "Unauthorized"}, "bad_key", "Unauthorized"),
    (402, {"object": "error", "message": "Enable pay-as-you-go", "type": "x", "code": "2314"},
     "no_credit", "Enable pay-as-you-go"),
    (400, {"object": "error", "message": "Invalid model: nope", "type": "invalid_model", "code": "1500"},
     "model_not_found", "Invalid model: nope"),
    (422, {"detail": [{"loc": ["body", "x"], "msg": "Extra inputs are not permitted"}]},
     "bad_request", "Extra inputs are not permitted"),
    (422, {"message": {"detail": [{"msg": "Field required"}]}}, "bad_request", "Field required"),
    (400, {"message": "Function calling is not enabled for this model"}, "no_tools",
     "Function calling is not enabled for this model"),
    (429, {"message": "Requests rate limit exceeded", "type": "rate_limited"}, "rate_limited",
     "Requests rate limit exceeded"),
    (500, {"detail": "oops"}, "provider_error", "oops"),
    (500, ["odd"], "provider_error", "Status 500"),
])
def test_mistral_says_what_is_wrong_in_its_own_shape(fake, status, body, code, detail):
    fake.says(Reply(status, [json.dumps(body).encode()], "application/json"))
    problem = fails(conversation(fake, MISTRAL))
    assert (problem.code, problem.detail) == (code, detail)


def test_mistral_reads_a_picture_and_keeps_to_the_schema(fake):
    fake.says(ai_fakes.mistral("{}"))
    run_round(about_a_picture(fake, MISTRAL))
    [body] = fake.posts
    assert body["messages"][1]["content"][0]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert body["response_format"] == {
        "type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": {"type": "object"}}}
    fake.says(Reply(400, [b'{"message": "Image input is not enabled for this model"}'], "application/json"))
    assert fails(about_a_picture(fake, MISTRAL)).code == "no_vision"


def _mistral_list(fake, rows):
    fake.models = rows
    return asyncio.run(providers.list_models(_Local(MISTRAL, fake.url, "", FAKE_KEY)))


def test_mistral_models_that_can_do_the_chat(fake):
    can = {"completion_chat": True, "function_calling": True}
    listed = _mistral_list(fake, [
        {"id": "old-1", "capabilities": can, "deprecation": "2026-10-31T00:00:00Z"},
        {"id": "embed", "capabilities": {"completion_chat": False}},
        {"id": "no-tools", "capabilities": {**can, "function_calling": False}},
        {"id": "for-code", "capabilities": {**can, "completion_fim": True}},
        {"id": "for-sound", "capabilities": {**can, "audio": True}},
        {"id": "unknown", "released_at": "soon"},
    ])
    assert [m["name"] for m in listed] == ["old-1 (being retired)", "unknown"]


def test_a_mistral_model_with_many_names_is_one_choice(fake):
    """As Mistral answers: the same model again for each of its names."""
    can = {"completion_chat": True, "function_calling": True, "vision": True}

    def model(name, released, *names):
        return [
            {"id": each, "name": name, "aliases": [n for n in names if n != each],
             "released_at": released, "capabilities": can} for each in names
        ]

    listed = _mistral_list(fake, [
        *model("mistral-small-2603", "2026-03-16",
               "mistral-small-2603", "magistral-small-latest", "mistral-small-latest"),
        *model("mistral-large-4", "2026-01-10", "mistral-large-4", "mistral-large-latest"),
        *model("mistral-5-flash", "2026-11-20", "mistral-5-flash", "mistral-5-0-flash"),
    ])
    assert [(m["id"], m["name"], m["recommended"]) for m in listed] == [
        ("mistral-large-latest", "mistral-large-latest (Jan 2026, reads pictures)", True),
        ("mistral-5-flash", "mistral-5-flash (Nov 2026, reads pictures)", False),
        ("mistral-small-latest", "mistral-small-latest (Mar 2026, reads pictures)", False),
    ]
    assert listed[2]["aliases"] == ["magistral-small-latest", "mistral-small-2603"]


@pytest.mark.parametrize("provider, older, newer", [
    (OPENAI, {"id": "a", "created": 1_750_000_000}, {"id": "b", "created": 1_790_000_000}),
    (ANTHROPIC, {"id": "a", "created_at": "2025-06-15T00:00:00Z"}, {"id": "b", "created_at": "2026-09-21T00:00:00Z"}),
])
def test_the_newest_model_is_first(fake, provider, older, newer):
    fake.models = [older, newer, {"id": "c"}]
    listed = asyncio.run(providers.list_models(_Local(provider, fake.url, "", FAKE_KEY)))
    assert [m["name"] for m in listed] == ["b (Sep 2026)", "a (Jun 2025)", "c"]


class _Local(Connection):
    """The fake is on this machine, where a fixed provider may not be."""

    private_ok = True


def test_the_picture_is_not_in_the_words_of_the_code():
    assert "jpeg" not in repr(providers.Picture(b"jpeg"))


@pytest.mark.parametrize("provider", list(FAKES))
def test_no_tools_is_no_key_and_not_an_empty_list(fake, provider):
    fake.says(FAKES[provider]("{}"))
    run_round(about_a_picture(fake, provider))
    assert not {"tools", "tool_choice", "cache_control"} & set(fake.posts[0])
