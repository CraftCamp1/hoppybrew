"""POST /api/csp-report: where browsers report CSP violations (#574).

Public, size-capped, rate-limited, and it logs a three-field summary: the
directive, the blocked URI without its query, the page path without its query.
"""

import json
import logging

import pytest

from api.endpoints import csp_report
from api.endpoints.csp_report import (
    MAX_REPORT_BYTES,
    _LogBudget,
    extract_violations,
    summarise,
)
from rate_limit import limiter

LEGACY = {
    "csp-report": {
        "document-uri": "https://hoppybrew.example/batches/12?token=secret#frag",
        "referrer": "https://someone.example/private?q=1",
        "violated-directive": "script-src-elem 'self' https://www.youtube.com",
        "effective-directive": "script-src-elem",
        "original-policy": "default-src 'self'",
        "disposition": "report",
        "blocked-uri": "https://evil.example/x.js?session=abc#f",
        "status-code": 200,
        "script-sample": "alert('user typed this')",
        "source-file": "https://hoppybrew.example/_nuxt/a.js",
        "line-number": 3,
    }
}

REPORTING_API = [
    {
        "type": "csp-violation",
        "age": 10,
        "url": "https://hoppybrew.example/library/videos/3?t=1",
        "user_agent": "Mozilla/5.0 (secret UA)",
        "body": {
            "documentURL": "https://hoppybrew.example/library/videos/3?t=1",
            "referrer": "",
            "blockedURL": "inline",
            "effectiveDirective": "style-src-elem",
            "originalPolicy": "default-src 'self'",
            "disposition": "report",
            "sample": "body{color:red}",
            "statusCode": 200,
        },
    },
    {"type": "deprecation", "body": {"id": "x"}},
]


@pytest.fixture(autouse=True)
def fresh_budget():
    csp_report.log_budget.reset()
    yield
    csp_report.log_budget.reset()


def _post(client, payload, content_type="application/csp-report"):
    body = payload if isinstance(payload, (bytes, str)) else json.dumps(payload)
    return client.post(
        "/csp-report", content=body, headers={"Content-Type": content_type}
    )


def _csp_lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "csp"]


def test_legacy_report_is_logged_without_query_strings_or_samples(client, caplog):
    with caplog.at_level(logging.WARNING, logger="csp"):
        response = _post(client, LEGACY)
    assert response.status_code == 204
    lines = _csp_lines(caplog)
    assert lines == [
        "CSP violation (report): directive=script-src-elem "
        "blocked=https://evil.example/x.js page=/batches/12"
    ]
    for leaked in ("secret", "session", "alert", "someone.example", "frag", "_nuxt"):
        assert leaked not in lines[0]


def test_reporting_api_batch_is_logged(client, caplog):
    with caplog.at_level(logging.WARNING, logger="csp"):
        response = _post(client, REPORTING_API, "application/reports+json")
    assert response.status_code == 204
    assert _csp_lines(caplog) == [
        "CSP violation (report): directive=style-src-elem blocked=inline "
        "page=/library/videos/3"
    ]


def test_the_endpoint_is_public_with_auth_enforced(root_client, monkeypatch):
    """The live configuration: auth on, TESTING off for the middleware."""
    import main

    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setattr(main.settings, "AUTH_ENABLED", True)
    response = root_client.post(
        "/api/csp-report",
        content=json.dumps(LEGACY),
        headers={"Content-Type": "application/csp-report"},
    )
    assert response.status_code == 204
    # ...and a neighbour is not.
    assert root_client.get("/api/recipes").status_code == 401


def test_an_oversized_body_is_dropped_unread(client, caplog):
    big = json.dumps({"csp-report": {"blocked-uri": "x" * (MAX_REPORT_BYTES + 10)}})
    with caplog.at_level(logging.WARNING, logger="csp"):
        response = _post(client, big)
    assert response.status_code == 204
    assert _csp_lines(caplog) == []


def test_garbage_is_a_quiet_204(client, caplog):
    with caplog.at_level(logging.WARNING, logger="csp"):
        for body in (b"not json", b"", b"[]", b"{}", b'{"csp-report": "no"}', b"[1, 2]"):
            assert _post(client, body).status_code == 204
    assert _csp_lines(caplog) == []


def test_the_same_violation_is_logged_once(client, caplog):
    with caplog.at_level(logging.WARNING, logger="csp"):
        for _ in range(5):
            _post(client, LEGACY)
    assert len(_csp_lines(caplog)) == 1


def test_the_log_budget_caps_distinct_lines():
    clock = [0.0]
    budget = _LogBudget(window=3600, budget=3, clock=lambda: clock[0])
    verdicts = [budget.admit(("report", "img-src", f"https://h{i}.example/", "/")) for i in range(6)]
    assert verdicts == ["log", "log", "log", "exhausted", None, None]
    clock[0] += 3600
    assert budget.admit(("report", "img-src", "https://h9.example/", "/")) == "log"


def test_log_injection_is_impossible():
    report = {
        "effective-directive": "script-src\nFAKE LOG LINE",
        "blocked-uri": "https://evil.example/a\r\nINJECTED b",
        "document-uri": "https://h.example/p\nq",
    }
    disposition, directive, blocked, page = summarise(report)
    assert directive == "unknown"
    assert "\n" not in blocked and "\r" not in blocked and " " not in blocked
    assert "\n" not in page


def test_blocked_uri_shapes():
    def blocked(value):
        return summarise({"blocked-uri": value})[2]

    assert blocked("eval") == "eval"
    assert blocked("inline") == "inline"
    assert blocked("data:image/png;base64,AAAA") == "data:"
    assert blocked("blob:https://h.example/uuid") == "blob:"
    assert blocked("https://user:pw@cdn.example:8443/a/b.js?x=1") == "https://cdn.example:8443/a/b.js"
    assert blocked("wss://ntfy.example/topic/ws") == "wss://ntfy.example/topic/ws"
    assert blocked("") == "none"
    assert blocked(42) == "none"


def test_only_csp_entries_of_a_reporting_batch_count():
    assert len(extract_violations(REPORTING_API)) == 1
    assert extract_violations({"something": "else"}) == []
    assert extract_violations("text") == []


def test_reports_are_rate_limited(client):
    limiter.reset()
    limiter.enabled = True
    try:
        statuses = [_post(client, LEGACY).status_code for _ in range(62)]
    finally:
        limiter.enabled = False
        limiter.reset()
    assert statuses[:60] == [204] * 60
    assert statuses[60] == 429
