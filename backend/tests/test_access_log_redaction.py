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


def test_leaves_other_tuple_elements_untouched():
    """Redaction must be scoped to the string(s) that actually carry a query
    string, not blanket-applied across every positional arg (method, HTTP
    version, status code, etc.)."""
    record = _record(
        "127.0.0.1:0",
        "GET",
        "/api/sessions/abc123/stream?access_token=SECRET789",
        "1.1",
        200,
    )
    RedactQueryTokenFilter().filter(record)
    assert record.args[0] == "127.0.0.1:0"
    assert record.args[1] == "GET"
    assert record.args[3] == "1.1"
    assert record.args[4] == 200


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


def test_non_tuple_args_are_left_alone_and_still_pass():
    """Uvicorn's access logger always formats from a positional args tuple,
    but the filter must degrade safely (no crash, no record drop) if some
    other logger using this same filter passes dict-style or no args.

    Builds each record with a safe empty-tuple `args`, then overwrites
    `record.args` directly afterward — constructing `logging.LogRecord`
    itself with a bare Mapping/str `args` triggers stdlib's own "mapping
    passed as sole argument" formatting path (`LogRecord.__init__`), which
    is unrelated to the filter behavior under test here.
    """
    for args in (None, {"key": "access_token=SECRET"}, "access_token=SECRET"):
        record = logging.LogRecord(
            name="uvicorn.access",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="plain message",
            args=(),
            exc_info=None,
        )
        record.args = args
        assert RedactQueryTokenFilter().filter(record) is True
        assert record.args == args


def test_install_attaches_filter_to_the_uvicorn_access_logger():
    logger = logging.getLogger("uvicorn.access")
    before = list(logger.filters)
    try:
        install_access_log_redaction()
        assert any(isinstance(f, RedactQueryTokenFilter) for f in logger.filters)
    finally:
        logger.filters = before
