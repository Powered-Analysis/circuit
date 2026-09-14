"""
`app.log_redaction` — falsifying tests written from spec, independent of the
implementation.

Governing PRD: PRD 1 (Authentication & Access Control), §Session & Token
Handling — "Fly.io backend validates the Supabase session token on every
request." `GET /api/sessions/{id}/stream` (PRD 1, PRD 4) must carry that
token as an `access_token` query param because native `EventSource` cannot
set an `Authorization` header. The governing commit for this module
(f9489a7, "Add Supabase auth + authorized_users denylist to both SSE
streams", closing issue #14) states the resulting hazard directly: uvicorn's
access logger writes the full request line — query string included — to
stdout/Fly logs on every stream open, so without a redaction filter a live,
still-valid session token would land in plaintext logs. Issue #14 itself
carries no line-item acceptance criteria beyond "PRD 1 auth end to end," so
the commit's own stated behavior is the most specific spec available and is
what these tests falsify.

Public interfaces exercised (from the code, not any PR narrative):
`app.log_redaction.RedactQueryTokenFilter` (a `logging.Filter`) and
`app.log_redaction.install_access_log_redaction()`.

Pure `logging`-module logic — nothing to mock at the `messages.create`
boundary.
"""
from __future__ import annotations

import logging

import pytest

from app.log_redaction import RedactQueryTokenFilter, install_access_log_redaction


def _record(*args: object) -> logging.LogRecord:
    record = logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg='%s - "%s %s HTTP/%s" %d',
        args=args,
        exc_info=None,
    )
    return record


def test_redacts_access_token_value_from_query_string():
    """The live session token itself must never survive into the log line."""
    record = _record(
        "127.0.0.1:0",
        "GET",
        "/api/sessions/abc123/stream?access_token=eyJsupersecrettoken.value",
        "1.1",
        200,
    )
    RedactQueryTokenFilter().filter(record)
    path_arg = record.args[2]
    assert "eyJsupersecrettoken.value" not in path_arg
    assert "access_token=[REDACTED]" in path_arg


def test_stops_redaction_at_next_query_param_not_the_whole_tail():
    """Only the token's own value is secret; a following `&foo=bar` param on
    the same query string is ordinary, non-sensitive request data and must
    survive redaction untouched."""
    record = _record(
        "127.0.0.1:0",
        "GET",
        "/api/sessions/abc123/stream?access_token=SECRET123&foo=bar",
        "1.1",
        200,
    )
    RedactQueryTokenFilter().filter(record)
    path_arg = record.args[2]
    assert path_arg == "/api/sessions/abc123/stream?access_token=[REDACTED]&foo=bar"


def test_redacts_token_when_it_is_not_the_first_query_param():
    record = _record(
        "127.0.0.1:0",
        "GET",
        "/api/sessions/abc123/stream?foo=bar&access_token=SECRET456",
        "1.1",
        200,
    )
    RedactQueryTokenFilter().filter(record)
    path_arg = record.args[2]
    assert "SECRET456" not in path_arg
    assert path_arg == "/api/sessions/abc123/stream?foo=bar&access_token=[REDACTED]"


@pytest.mark.parametrize("args", [
    ("127.0.0.1:0", "GET", "/api/sessions/abc123/stream?access_token=SECRET789", "1.1", 200),
    None,
    {"key": "access_token=SECRET"},
    "access_token=SECRET",
], ids=["tuple-other-args", "none", "mapping", "bare-string"])
def test_non_path_args_pass_through_untouched(args):
    """Redaction is scoped to the query-string arg only: it must never corrupt the
    other positional args (client, method, HTTP version, status), and must degrade
    safely -- no crash, no dropped record -- when a logger passes a non-tuple args
    shape (None / mapping / bare string) instead of uvicorn's positional tuple."""
    record = logging.LogRecord(
        name="uvicorn.access", level=logging.INFO, pathname=__file__,
        lineno=1, msg="plain message", args=(), exc_info=None,
    )
    record.args = args
    assert RedactQueryTokenFilter().filter(record) is True
    if isinstance(args, tuple):
        assert record.args[0] == "127.0.0.1:0"
        assert record.args[1] == "GET"
        assert record.args[3] == "1.1"
        assert record.args[4] == 200
    else:
        assert record.args == args


def test_request_lines_without_a_token_are_unmodified():
    """A route with no `access_token` query param (the overwhelming majority
    of traffic) must pass through byte-for-byte."""
    record = _record("127.0.0.1:0", "GET", "/api/rate-limit", "1.1", 200)
    RedactQueryTokenFilter().filter(record)
    assert record.args[2] == "/api/rate-limit"


def test_filter_never_drops_the_log_record():
    """A `logging.Filter.filter()` returning falsy would silently discard the
    access-log line entirely; redaction must never do that."""
    record = _record(
        "127.0.0.1:0",
        "GET",
        "/api/sessions/abc123/stream?access_token=SECRET000",
        "1.1",
        200,
    )
    assert RedactQueryTokenFilter().filter(record) is True


def test_install_attaches_filter_to_the_uvicorn_access_logger():
    logger = logging.getLogger("uvicorn.access")
    before = list(logger.filters)
    try:
        install_access_log_redaction()
        assert any(isinstance(f, RedactQueryTokenFilter) for f in logger.filters)
    finally:
        logger.filters = before
