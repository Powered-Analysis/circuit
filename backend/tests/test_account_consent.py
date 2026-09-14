"""
POST /api/account/consent — server-side consent recording (PRD 9 §user_profiles
/ PRD 10 §134) — a discrepancy the V&V audit verified directly in code (issue
#215), fixed on `main` in PR #229: `app.db.repos.user_profiles.record_consent`
now exists and a new authenticated route calls it on disclosure acknowledgement.

Governing spec:
  - PRD 10 (refs/circuit-prds/v1/prd10_web_application_ui.md), § Privacy
    Disclosure Rendering, line 134: "First-session modal — user must
    acknowledge to proceed. Writes `consent_granted = True` +
    `consent_timestamp`."
  - PRD 9 (refs/circuit-prds/v1/prd9_data_logging_privacy.md), `user_profiles`
    — privacy fields: `consent_granted` "v1: set True when the user
    acknowledges the disclosure"; `consent_timestamp` "when consent_granted
    was last set or changed." PRD 9 §Consent & Disclosure Model: "One
    disclosure per user" / "no further consent interaction" afterward — i.e.
    a repeat acknowledgement must not error, just re-record the same fact.

Before the fix, nothing in `app/` ever wrote these columns — no code path
even inserted a `user_profiles` row (PRD 1's auth flow delegates entirely to
Supabase Auth) — so they only ever held their creation-time schema defaults
regardless of whether the modal was shown or acknowledged.

Two layers, matching the split convention in test_account_deletion_route.py /
test_data_deletion.py:
  - HTTP-layer (`app.api.account.acknowledge_disclosure`): mocked at the
    repo-function boundary (`get_pool`, `record_consent`), no real Postgres.
  - Repo-layer (`record_consent`'s `INSERT ... ON CONFLICT DO UPDATE`): needs
    real SQL evaluation, so it runs against a live Postgres via
    `pool_or_skip` (conftest.py), skipping when none is configured.
"""
from __future__ import annotations

import inspect
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.params import Depends

from app.api import account as account_mod
from app.api.account import acknowledge_disclosure
from app.auth import AuthenticatedUser, require_user
from app.db.repos.user_profiles import record_consent
from tests.conftest import pool_or_skip


def _user(user_id) -> AuthenticatedUser:
    return AuthenticatedUser(user_id=user_id, email="user@example.com")


# ── Auth wiring (structural regression guard) ────────────────────────────────

def test_acknowledge_disclosure_route_requires_auth_dependency():
    """A future edit that drops `Depends(require_user)` here would let anyone
    record consent for no session at all."""
    params = inspect.signature(acknowledge_disclosure).parameters
    assert list(params) == ["user"]
    default = params["user"].default
    assert isinstance(default, Depends)
    assert default.dependency is require_user


# ── HTTP-layer contract ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_acknowledge_disclosure_records_consent_for_the_authenticated_caller():
    """PRD 10 line 134: acknowledging the modal 'writes consent_granted = True
    + consent_timestamp' for the caller who acknowledged it -- v1 has no
    decline path, so this always records granted=True, and the timestamp is
    taken server-side (never from the request, so it can't be backdated)."""
    caller_id = uuid4()
    pool = object()
    before = datetime.now(timezone.utc)

    with patch.object(account_mod, "get_pool", AsyncMock(return_value=pool)), \
         patch.object(account_mod, "record_consent", AsyncMock()) as record_mock:
        response = await acknowledge_disclosure(_user(caller_id))

    after = datetime.now(timezone.utc)
    assert response.status_code == 204
    record_mock.assert_awaited_once()
    args, kwargs = record_mock.await_args
    assert args[0] is pool
    assert args[1] == caller_id
    assert kwargs["granted"] is True
    assert before <= kwargs["when"] <= after


@pytest.mark.asyncio
async def test_acknowledge_disclosure_never_leaks_across_two_different_callers():
    first_caller, second_caller = uuid4(), uuid4()
    assert first_caller != second_caller

    with patch.object(account_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(account_mod, "record_consent", AsyncMock()) as record_mock:
        await acknowledge_disclosure(_user(first_caller))
        await acknowledge_disclosure(_user(second_caller))

    assert [call.args[1] for call in record_mock.await_args_list] == [first_caller, second_caller]


# ── Repo-layer: real SQL evaluation (ON CONFLICT upsert) ─────────────────────

@pytest.mark.db
@pytest.mark.asyncio
async def test_record_consent_inserts_a_new_row_when_the_user_has_none():
    pool = await pool_or_skip()
    user_id = uuid4()
    when = datetime(2026, 9, 14, 12, 0, tzinfo=timezone.utc)

    try:
        await record_consent(pool, user_id, granted=True, when=when)
        row = await pool.fetchrow(
            "SELECT consent_granted, consent_timestamp FROM user_profiles WHERE user_id = $1", user_id
        )
        assert row is not None, "record_consent must insert a row for a user with none yet"
        assert row["consent_granted"] is True
        assert row["consent_timestamp"] == when
    finally:
        await pool.execute("DELETE FROM user_profiles WHERE user_id = $1", user_id)


@pytest.mark.db
@pytest.mark.asyncio
async def test_record_consent_upserts_on_a_repeat_acknowledgement_rather_than_erroring():
    """PRD 9: 'one disclosure per user' -- a repeat call (e.g. re-visiting the
    disclosure from settings) must not error or duplicate the row, and the
    later call's values win."""
    pool = await pool_or_skip()
    user_id = uuid4()
    first_when = datetime(2026, 9, 1, tzinfo=timezone.utc)
    second_when = first_when + timedelta(days=5)

    try:
        await record_consent(pool, user_id, granted=True, when=first_when)
        await record_consent(pool, user_id, granted=True, when=second_when)

        rows = await pool.fetch("SELECT consent_timestamp FROM user_profiles WHERE user_id = $1", user_id)
        assert len(rows) == 1, "a repeat acknowledgement must upsert, not insert a second row"
        assert rows[0]["consent_timestamp"] == second_when
    finally:
        await pool.execute("DELETE FROM user_profiles WHERE user_id = $1", user_id)
