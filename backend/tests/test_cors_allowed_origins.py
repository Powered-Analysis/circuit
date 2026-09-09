"""
CORS origin allowlist — falsifying tests written from spec, independent of
the implementation.

Governing issue: #25 ("C15: Prod readiness"), acceptance criterion: "CORS
locked down from `*` to the real origin." The issue itself doesn't spell out
mechanism (env var name, parsing shape) — that's an implementation choice —
but the *outcome* it demands is unambiguous: the API must not answer
cross-origin preflights as if any origin were trusted, and the origin(s) it
does trust must be the app's real production domain.

Governing spec: refs/circuit-prds/v1/technical_architecture_spec.md, decision
A-5 (line 495) — "custom domain = **getcircuit.app**... registrar DNS and
issued TLS certs (apex + `www`)... on the production app `circuit-app`." That
resolves "the real origin" to `https://getcircuit.app` and
`https://www.getcircuit.app`.

Public interfaces exercised (from the code, not any PR narrative):
`app.config.Settings.cors_allowed_origins: str` (comma-separated) and its
`.cors_allowed_origins_list` property, plus `app.main`'s
`app.add_middleware(CORSMiddleware, allow_origins=settings.cors_allowed_origins_list, ...)`
wiring.

Uses Starlette's TestClient for the end-to-end preflight checks — unlike most
of this suite, CORS is inherently a middleware-layer behavior that runs
*before* routing/dependencies, so it can't be exercised by calling a route
function directly. No real Postgres pool is touched: the TestClient is never
entered as a context manager, so the app's `lifespan` (which warms the DB
pool) never runs, and CORSMiddleware answers a preflight OPTIONS request
itself without reaching any route.
"""
from __future__ import annotations

import pytest
from starlette.middleware.cors import CORSMiddleware
from starlette.testclient import TestClient

from app.config import Settings
from app.main import app


@pytest.fixture
def clean_cors_env(monkeypatch):
    """Isolate default-settings assertions from whatever CORS_ALLOWED_ORIGINS
    happens to be set in the ambient environment."""
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)


# ── Settings parsing (unit-level) ────────────────────────────────────────────

def test_default_cors_origins_are_not_wildcard(clean_cors_env):
    """Direct falsification of the issue #25 acceptance criterion: the
    default policy must not be the old `["*"]` (accept any origin)."""
    origins = Settings().cors_allowed_origins_list
    assert origins, "default CORS origins must not be empty (fail open)"
    assert "*" not in origins


def test_default_cors_origins_are_the_real_production_domain(clean_cors_env):
    """Tech spec A-5: the real origin is getcircuit.app (apex + www)."""
    assert Settings().cors_allowed_origins_list == [
        "https://getcircuit.app",
        "https://www.getcircuit.app",
    ]


def test_cors_allowed_origins_list_parses_comma_separated_values():
    origins = Settings(
        cors_allowed_origins="https://a.example,https://b.example"
    ).cors_allowed_origins_list
    assert origins == ["https://a.example", "https://b.example"]


def test_cors_allowed_origins_list_strips_whitespace_and_drops_empty_entries():
    origins = Settings(
        cors_allowed_origins=" https://a.example ,, https://b.example,"
    ).cors_allowed_origins_list
    assert origins == ["https://a.example", "https://b.example"]


def test_empty_cors_origins_setting_fails_closed_not_open():
    """An empty/misconfigured value must resolve to *no* trusted origins, not
    silently reopen to accept-everything."""
    assert Settings(cors_allowed_origins="").cors_allowed_origins_list == []


# ── Structural regression guard on the wired middleware ─────────────────────

def test_cors_middleware_is_wired_without_wildcard_allow_origins():
    """A future edit that reverts `allow_origins` back to `["*"]` (or drops
    the kwarg, which starlette defaults to `["*"]`) should fail here even
    before any HTTP call is made."""
    cors_entries = [m for m in app.user_middleware if m.cls is CORSMiddleware]
    assert len(cors_entries) == 1
    allow_origins = cors_entries[0].kwargs["allow_origins"]
    assert allow_origins != ["*"]
    assert "*" not in allow_origins


# ── End-to-end preflight behavior ────────────────────────────────────────────

def test_disallowed_origin_gets_no_cors_allow_header():
    """An arbitrary, untrusted site's preflight must not be granted access —
    the direct falsification of "locked down from `*`"."""
    client = TestClient(app)
    response = client.options(
        "/api/submissions",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in {
        k.lower() for k in response.headers.keys()
    }


def test_allowed_production_origin_is_echoed_back():
    client = TestClient(app)
    response = client.options(
        "/api/submissions",
        headers={
            "Origin": "https://getcircuit.app",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.headers.get("access-control-allow-origin") == "https://getcircuit.app"
