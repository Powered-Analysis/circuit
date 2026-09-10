"""
GET /api/rate-limit — live remaining-count endpoint (PRD 8) — falsifying
tests written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd8_rate_limiting_request_lifecycle.md

  - User Goals: "See the live number of submissions I have remaining before
    reset ('X of 10 left; resets at midnight UTC in 4h 12m') ... This is a
    number of submissions remaining, not a percent."
  - Operator Controls / Edge Cases: "Operator override mid-day — new
    `daily_limit` applies immediately; user reload or next submit reflects
    the new cap." The endpoint must therefore read live status for the
    calling user, not a cached or shared value.
  - Integration Points: "PRD 10 (Web UI) — renders the live remaining-count
    display" from this endpoint.

Governing issue: #15 ("C04: PRD 8 rate limiting"), acceptance criteria:
"Atomic check-and-increment against the existing `rate_limits` table, 10
reviews/user/day, an override path, and a remaining-count endpoint." This
file is scoped to the fourth item — the remaining-count endpoint itself.
`check_and_increment`'s atomic dispatch-gate behavior is already covered
independently in test_rate_limit_dispatch.py; this file is scoped to the
read-only HTTP-layer contract only, same split as test_account_deletion_route.py
vs test_data_deletion.py.

Public interface exercised (from the diff, not any PR description):
`app.api.rate_limit.rate_limit_status(user: AuthenticatedUser =
Depends(require_user)) -> RateLimitStatus`, backed by
`app.db.repos.rate_limits.get_status(pool, user_id) -> RateLimitStatus`
(fields `limit`, `used`, `remaining`, `resets_at`).

Mocked at the repo-function boundary (`get_pool`, `get_status`) — no real
Postgres pool available to this suite, same convention as
test_account_deletion_route.py / test_rate_limit_dispatch.py.
"""
from __future__ import annotations

import inspect
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.params import Depends

from app.api import rate_limit as rate_limit_mod
from app.api.rate_limit import rate_limit_status
from app.auth import AuthenticatedUser, require_user
from app.db.repos.rate_limits import RateLimitStatus


def _user(user_id) -> AuthenticatedUser:
    return AuthenticatedUser(user_id=user_id, email="user@example.com")


def _status(**overrides) -> RateLimitStatus:
    defaults = dict(
        limit=10, used=3, remaining=7,
        resets_at=datetime(2026, 9, 11, tzinfo=timezone.utc),
    )
    defaults.update(overrides)
    return RateLimitStatus(**defaults)


# ── Auth wiring (structural regression guard) ────────────────────────────────

def test_rate_limit_status_route_requires_auth_dependency():
    """A future edit that drops `Depends(require_user)` from this route would
    let anyone read anyone's remaining-count with no session at all — guard
    the signature directly, mirroring test_account_deletion_route.py's check
    on the sibling account-data-deletion route."""
    params = inspect.signature(rate_limit_status).parameters
    assert list(params) == ["user"]
    default = params["user"].default
    assert isinstance(default, Depends)
    assert default.dependency is require_user


# ── Ownership: the looked-up user_id always comes from the verified token ──

@pytest.mark.asyncio
async def test_rate_limit_status_scopes_lookup_to_the_authenticated_caller():
    """The route takes no path/query user id — the only input is the
    `require_user`-verified caller — so the status it fetches must always be
    for the caller's own user_id, never a different one."""
    caller_id = uuid4()
    pool = object()

    with patch.object(rate_limit_mod, "get_pool", AsyncMock(return_value=pool)), \
         patch.object(rate_limit_mod, "get_status", AsyncMock(return_value=_status())) as get_status_mock:
        await rate_limit_status(_user(caller_id))

    get_status_mock.assert_awaited_once_with(pool, caller_id)


@pytest.mark.asyncio
async def test_rate_limit_status_never_leaks_across_two_different_callers():
    """Two distinct callers in sequence must each only ever read their own
    status — falsifies any accidental sharing of module-level state between
    requests (e.g. a cached pool or status keyed by something other than the
    verified caller)."""
    first_caller, second_caller = uuid4(), uuid4()
    assert first_caller != second_caller
    pool = object()

    with patch.object(rate_limit_mod, "get_pool", AsyncMock(return_value=pool)), \
         patch.object(rate_limit_mod, "get_status", AsyncMock(return_value=_status())) as get_status_mock:
        await rate_limit_status(_user(first_caller))
        await rate_limit_status(_user(second_caller))

    assert [call.args[1] for call in get_status_mock.await_args_list] == [first_caller, second_caller]


# ── Response contract: the live count PRD 10 renders ───────────────────────

@pytest.mark.asyncio
async def test_rate_limit_status_returns_get_status_result_directly():
    """PRD 8's User Goals name the exact fields the remaining-count display
    needs (limit, used/remaining, reset time). The route must surface
    `get_status`'s result unmodified -- it does not recompute or reshape it."""
    expected = _status(limit=10, used=4, remaining=6)

    with patch.object(rate_limit_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(rate_limit_mod, "get_status", AsyncMock(return_value=expected)):
        result = await rate_limit_status(_user(uuid4()))

    assert result == expected
    assert result.remaining == 6


@pytest.mark.asyncio
async def test_rate_limit_status_reflects_operator_override_of_zero_immediately():
    """Edge Cases: "Operator override mid-day — new `daily_limit` applies
    immediately." A `daily_limit` of 0 (an operator lockout) is a legitimate
    live value -- `remaining` must reflect it as 0, not be coerced to some
    default/minimum that would mask the override."""
    locked_out = _status(limit=0, used=0, remaining=0)

    with patch.object(rate_limit_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(rate_limit_mod, "get_status", AsyncMock(return_value=locked_out)):
        result = await rate_limit_status(_user(uuid4()))

    assert result.limit == 0
    assert result.remaining == 0
