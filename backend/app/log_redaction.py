"""Keep bearer tokens that ride in the query string out of the access log.

`GET /api/sessions/{id}/stream` must carry the Supabase access token as an
`access_token` query param, because native EventSource cannot set an
Authorization header (PRD 1 / see app/auth.py). Uvicorn's access logger writes
the full request line — query string included — so without this the live
session token would land in stdout / Fly logs on every stream open.
"""
from __future__ import annotations

import logging
import re

_QUERY_TOKEN_RE = re.compile(r"(access_token=)[^&\s]+")


class RedactQueryTokenFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Uvicorn's access log formats from a positional args tuple; leave any
        # other shape (dict-style args, no args) untouched.
        if isinstance(record.args, tuple):
            record.args = tuple(
                _QUERY_TOKEN_RE.sub(r"\1[REDACTED]", a) if isinstance(a, str) else a
                for a in record.args
            )
        return True


def install_access_log_redaction() -> None:
    logging.getLogger("uvicorn.access").addFilter(RedactQueryTokenFilter())
