"""
`app/auth.py` -- Supabase token verification, dev-bypass, and the
`authorized_users` denylist gate (PRD 1) -- falsifying tests written from
spec and issue, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd1_authentication_access_control.md

  - "Authorized Users Table" (P0): "The `authorized_users` table operates
    as a denylist, not an allowlist: the backend checks it for an explicit
    deactivation on every request (not only at sign-in), so a deactivated
    account is blocked immediately mid-session. Absence of a row is not a
    block -- the row is created on first sign-in."
  - "Deactivation is the only access control: setting `is_active = false`
    blocks that account on the next request, since auth status is checked
    on every API call -- so deactivation takes effect immediately, not
    only at the next sign-in."

Issue #14 ("C03: PRD 1 auth") acceptance criteria: "Supabase JWT
verification on both SSE streams, an `authorized_users` check, a denylist,
and a dev-bypass for local work." This file covers the first three
criteria's actual dispatch logic in `app/auth.py`; `check_active`'s own SQL
semantics against a real `authorized_users` row are covered separately in
`test_authorized_users_denylist_sql.py`.

Per the SDET independence rule, these tests are derived from PRD 1 and
issue #14 only, never from any PR's description or rationale -- there is
no single feature PR to read here; `app/auth.py` predates the per-cycle-
issue convention, so this is spec-derived backlog coverage (docs/team/
sdet.md's "First runs (backfill)" mode, applied to a fresh gap found on a
night with no new merges -- see issue #43).

Every other test file in this suite that touches an authenticated route
overrides FastAPI's `Depends(require_user)` wholesale with a fake
`AuthenticatedUser` (see `test_account_deletion_route.py`,
`test_rate_limit_status_route.py`, etc.), which is correct for testing
those routes in isolation but means `require_user`'s own dispatch logic --
token extraction, Supabase verification, and the denylist gate -- has had
zero direct test coverage anywhere in the suite before this file.

Mocked at the shared `httpx.AsyncClient` boundary (`_get_auth_client`, the
external call in `verify_supabase_token`) and at `app.auth.authorized_users.check_active`
(the external call is Postgres, covered directly by
`test_authorized_users_denylist_sql.py` instead) -- never deeper, mirroring
the `messages.create`-boundary convention extended to this module's own
external calls.
"""
from __future__ import annotations

from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException, Request

from app import auth as auth_mod
from app.auth import (
    DEV_USER_EMAIL,
    DEV_USER_ID,
    AuthenticatedUser,
    _DEACTIVATED_MESSAGE,
    _INVALID_SESSION_MESSAGE,
    _UNAVAILABLE_MESSAGE,
    extract_bearer_token,
    require_user,
    verify_supabase_token,
)


def _make_request(headers: dict[str, str] | None = None, query_string: str = "") -> Request:
    raw_headers = [
        (k.lower().encode(), v.encode()) for k, v in (headers or {}).items()
    ]
    scope = {
        "type": "http",
        "headers": raw_headers,
        "query_string": query_string.encode(),
        "method": "GET",
        "path": "/api/x",
    }
    return Request(scope)


# ── extract_bearer_token: header-first, query-param-fallback pure logic ────


def test_extract_bearer_token_reads_from_authorization_header():
    assert extract_bearer_token("Bearer abc123", {}) == "abc123"


def test_extract_bearer_token_scheme_match_is_case_insensitive():
    assert extract_bearer_token("bearer abc123", {}) == "abc123"


def test_extract_bearer_token_falls_back_to_query_param_when_header_absent():
    """PRD 1 / `extract_bearer_token`'s own docstring: `GET
    /api/sessions/{id}/stream` is opened by a native browser `EventSource`,
    which cannot set custom headers, so the token must be recoverable from
    `?access_token=` instead."""
    assert extract_bearer_token(None, {"access_token": "xyz"}) == "xyz"


def test_extract_bearer_token_header_wins_over_query_param_when_both_present():
    assert extract_bearer_token("Bearer abc123", {"access_token": "xyz"}) == "abc123"


def test_extract_bearer_token_non_bearer_scheme_falls_through_to_query_param():
    assert extract_bearer_token("Basic abc123", {"access_token": "xyz"}) == "xyz"


def test_extract_bearer_token_empty_bearer_value_falls_through_to_query_param():
    """A header of exactly `"Bearer"` (no token after the scheme) must not be
    treated as a present-but-empty token -- `partition(" ")` leaves `value`
    empty, which must fall through rather than return `""`."""
    assert extract_bearer_token("Bearer", {"access_token": "xyz"}) == "xyz"


def test_extract_bearer_token_returns_none_when_neither_present():
    assert extract_bearer_token(None, {}) is None
    assert extract_bearer_token(None, None) is None


# ── verify_supabase_token: mocked at the shared httpx.AsyncClient boundary ──


class _FakeResponse:
    def __init__(self, status_code: int, json_data=None, json_error: Exception | None = None):
        self.status_code = status_code
        self._json_data = json_data
        self._json_error = json_error

    def json(self):
        if self._json_error is not None:
            raise self._json_error
        return self._json_data


class _FakeAsyncClient:
    def __init__(self, response=None, exc: Exception | None = None, recorder: list | None = None):
        self._response = response
        self._exc = exc
        self._recorder = recorder

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    async def get(self, url, headers=None):
        if self._recorder is not None:
            self._recorder.append((url, headers))
        if self._exc is not None:
            raise self._exc
        return self._response


def _install_fake_supabase(monkeypatch, *, response=None, exc=None, recorder=None):
    # `verify_supabase_token` reuses one process-wide client via
    # `_get_auth_client` (a client-per-request cost a TLS handshake per API
    # call); patch that seam rather than `httpx.AsyncClient`, which a cached
    # real client would otherwise bypass after its first construction.
    fake = _FakeAsyncClient(response=response, exc=exc, recorder=recorder)
    monkeypatch.setattr(auth_mod, "_get_auth_client", lambda: fake)


async def test_verify_supabase_token_returns_authenticated_user_on_200(monkeypatch):
    user_id = str(uuid4())
    _install_fake_supabase(
        monkeypatch, response=_FakeResponse(200, {"id": user_id, "email": "person@example.com"})
    )

    user = await verify_supabase_token("sometoken")

    assert isinstance(user, AuthenticatedUser)
    assert (str(user.user_id), user.email) == (user_id, "person@example.com")


async def test_verify_supabase_token_sends_bearer_and_apikey_headers(monkeypatch):
    """Issue #14: "Supabase JWT verification" -- the token must ride the
    `Authorization: Bearer` header (not e.g. a query param) and the request
    must carry Supabase's `apikey` header, per `settings.supabase_publishable_key`."""
    recorder: list = []
    _install_fake_supabase(
        monkeypatch,
        response=_FakeResponse(200, {"id": str(uuid4()), "email": "person@example.com"}),
        recorder=recorder,
    )

    await verify_supabase_token("my-jwt")

    assert len(recorder) == 1
    _url, headers = recorder[0]
    assert headers["Authorization"] == "Bearer my-jwt"
    assert "apikey" in headers


async def test_verify_supabase_token_raises_401_on_non_200_status(monkeypatch):
    _install_fake_supabase(monkeypatch, response=_FakeResponse(401))

    with pytest.raises(HTTPException) as exc_info:
        await verify_supabase_token("bad-token")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == _INVALID_SESSION_MESSAGE


async def test_verify_supabase_token_raises_401_on_malformed_json_body(monkeypatch):
    """A 200 response missing the expected `id`/`email` fields must still
    fail closed as an invalid session, not raise an unhandled `KeyError`."""
    _install_fake_supabase(monkeypatch, response=_FakeResponse(200, {"unexpected": "shape"}))

    with pytest.raises(HTTPException) as exc_info:
        await verify_supabase_token("weird-token")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == _INVALID_SESSION_MESSAGE


async def test_verify_supabase_token_fails_closed_with_503_when_supabase_unreachable(monkeypatch):
    """`app/auth.py`'s own comment: a transport failure must "fail closed,
    but leave an operator a signal to tell 'auth service down' from 'bad
    token' apart" -- distinct 503, not the 401 used for a bad/expired token."""
    _install_fake_supabase(monkeypatch, exc=httpx.ConnectError("connection refused"))

    with pytest.raises(HTTPException) as exc_info:
        await verify_supabase_token("some-secret-token")

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == _UNAVAILABLE_MESSAGE


async def test_verify_supabase_token_connection_failure_never_leaks_token_in_detail(monkeypatch):
    """`app/auth.py`'s own comment: "The token rides an Authorization
    header, not the URL, so it is not present in this exception" -- a
    future edit that built the raised detail from `str(exc)` instead of
    the fixed `_UNAVAILABLE_MESSAGE` constant would risk leaking a token
    embedded in a transport error's own text."""
    secret_token = "super-secret-token-value"
    _install_fake_supabase(
        monkeypatch, exc=httpx.ConnectError(f"connection refused (token={secret_token})")
    )

    with pytest.raises(HTTPException) as exc_info:
        await verify_supabase_token(secret_token)

    assert secret_token not in str(exc_info.value.detail)


# ── require_user: dev-bypass, token dispatch, and the denylist gate ───────


def _patch_check_active(monkeypatch, *, result: bool, recorder: list | None = None):
    async def _fake_check_active(pool, email):
        if recorder is not None:
            recorder.append(email)
        return result

    monkeypatch.setattr(auth_mod.authorized_users, "check_active", _fake_check_active)
    monkeypatch.setattr(auth_mod, "get_pool", lambda: _AwaitableNone())


class _AwaitableNone:
    def __await__(self):
        async def _inner():
            return None

        return _inner().__await__()


async def test_require_user_raises_401_when_no_token_present(monkeypatch):
    calls: list = []
    _patch_check_active(monkeypatch, result=True, recorder=calls)
    monkeypatch.setattr(auth_mod.settings, "auth_dev_bypass", False)
    request = _make_request()

    with pytest.raises(HTTPException) as exc_info:
        await require_user(request)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == _INVALID_SESSION_MESSAGE
    assert calls == [], "the denylist must never be consulted when no token was even presented"


async def test_require_user_returns_verified_user_when_active(monkeypatch):
    monkeypatch.setattr(auth_mod.settings, "auth_dev_bypass", False)
    _patch_check_active(monkeypatch, result=True)

    async def _fake_verify(token):
        return AuthenticatedUser(user_id=uuid4(), email="person@example.com")

    monkeypatch.setattr(auth_mod, "verify_supabase_token", _fake_verify)
    request = _make_request(headers={"Authorization": "Bearer sometoken"})

    user = await require_user(request)

    assert user.email == "person@example.com"


async def test_require_user_raises_403_when_denylisted(monkeypatch):
    """PRD 1: "setting `is_active = false` blocks that account on the next
    request ... deactivation takes effect immediately.\""""
    monkeypatch.setattr(auth_mod.settings, "auth_dev_bypass", False)
    _patch_check_active(monkeypatch, result=False)

    async def _fake_verify(token):
        return AuthenticatedUser(user_id=uuid4(), email="revoked@example.com")

    monkeypatch.setattr(auth_mod, "verify_supabase_token", _fake_verify)
    request = _make_request(headers={"Authorization": "Bearer sometoken"})

    with pytest.raises(HTTPException) as exc_info:
        await require_user(request)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == _DEACTIVATED_MESSAGE


async def test_require_user_checks_denylist_keyed_by_email_not_user_id(monkeypatch):
    """PRD 1: "`authorized_users` stored ... keyed by email" -- a bug that
    passed the Supabase `user_id` instead of the email to `check_active`
    would silently check the wrong key."""
    monkeypatch.setattr(auth_mod.settings, "auth_dev_bypass", False)
    calls: list = []
    _patch_check_active(monkeypatch, result=True, recorder=calls)

    async def _fake_verify(token):
        return AuthenticatedUser(user_id=uuid4(), email="keyed-by-email@example.com")

    monkeypatch.setattr(auth_mod, "verify_supabase_token", _fake_verify)
    request = _make_request(headers={"Authorization": "Bearer sometoken"})

    await require_user(request)

    assert calls == ["keyed-by-email@example.com"]


async def test_require_user_dev_bypass_returns_fixed_dev_user_without_calling_supabase(monkeypatch):
    monkeypatch.setattr(auth_mod.settings, "auth_dev_bypass", True)
    _patch_check_active(monkeypatch, result=True)

    async def _fail_if_called(token):
        raise AssertionError("verify_supabase_token must not be called under AUTH_DEV_BYPASS")

    monkeypatch.setattr(auth_mod, "verify_supabase_token", _fail_if_called)
    request = _make_request()

    user = await require_user(request)

    assert (user.user_id, user.email) == (DEV_USER_ID, DEV_USER_EMAIL)


async def test_require_user_dev_bypass_still_enforces_the_denylist(monkeypatch):
    """`app/auth.py`'s own comment on `DEV_USER_ID`: dev-bypass exists so
    local dev can "exercise the denylist / revoked-access path without a
    real Supabase project" -- so a deactivated dev user must still be
    blocked, not waved through because the token check was skipped."""
    monkeypatch.setattr(auth_mod.settings, "auth_dev_bypass", True)
    _patch_check_active(monkeypatch, result=False)
    request = _make_request()

    with pytest.raises(HTTPException) as exc_info:
        await require_user(request)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == _DEACTIVATED_MESSAGE
