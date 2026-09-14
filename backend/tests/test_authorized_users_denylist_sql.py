"""
`authorized_users`' self-registering denylist SQL (PRD 1) -- falsifying
tests written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd1_authentication_access_control.md

  - "Authorized Users Table" (P0): "`authorized_users` stored in a Supabase
    Postgres table keyed by email, with an `is_active` flag (default
    `true`) ... The row is created automatically on first successful
    sign-in."
  - "Deactivation is the only access control: setting `is_active = false`
    blocks that account on the next request ... Deactivation is soft
    (toggle the flag), never delete -- preserves audit history."
  - "The `authorized_users` table operates as a denylist, not an
    allowlist: the backend checks it for an explicit deactivation on every
    request (not only at sign-in) ... Absence of a row is not a block --
    the row is created on first sign-in."

Issue #14 ("C03: PRD 1 auth") acceptance criteria: "an `authorized_users`
check, a denylist". This file is scoped to `check_active`'s actual SQL
semantics -- the single `INSERT ... ON CONFLICT DO UPDATE ... RETURNING`
statement -- which no test in the suite exercised against a real Postgres
row before this file (`app/auth.py`'s own dispatch logic around it is
covered by `test_auth_access_control.py`, mocked at this function's
boundary instead).

Public interface under test: `app.db.repos.authorized_users.check_active(
pool: asyncpg.Pool, email: str) -> bool`, against the real
`authorized_users` table in `app/db/schema.sql` (`email TEXT PRIMARY KEY`,
`is_active BOOLEAN NOT NULL DEFAULT TRUE`).

Requires a live Postgres reachable via `DATABASE_URL`, reusing conftest.py's
`pool_or_skip` convention (first established in
`test_reviewer_log_error_detail_upsert.py`, PR #154) -- the behavior under
test is Postgres's own `ON CONFLICT` evaluation, which mocking `asyncpg`
could not faithfully stand in for. Skips (not fails) when no such Postgres
is reachable.
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from app.db.repos.authorized_users import check_active
from tests.conftest import pool_or_skip

# Behavior under test lives in Postgres's own SQL evaluation, so it runs against a
# real database (circuit-ci in CI, issue #70), not a mock. See conftest.pool_or_skip.
pytestmark = pytest.mark.db


def _unique_email() -> str:
    return f"sdet-{uuid4()}@example.test"


async def _row(pool, email):
    return await pool.fetchrow(
        "SELECT is_active, created_at FROM authorized_users WHERE email = $1", email
    )


@pytest.fixture
async def _cleanup():
    emails: list = []
    pool = await pool_or_skip()
    yield pool, emails
    if emails:
        await pool.execute("DELETE FROM authorized_users WHERE email = ANY($1::text[])", emails)


@pytest.mark.asyncio
async def test_check_active_self_registers_new_email_as_active_by_default(_cleanup):
    pool, emails = _cleanup
    email = _unique_email()
    emails.append(email)

    result = await check_active(pool, email)

    assert result is True, (
        "PRD 1: 'is_active flag (default true)' -- a brand-new email seen "
        "for the first time must self-register as active, not blocked"
    )
    row = await _row(pool, email)
    assert row is not None, "the row must actually be created, not just the return value computed"
    assert row["is_active"] is True
    assert row["created_at"] is not None


@pytest.mark.asyncio
async def test_check_active_does_not_reset_is_active_on_repeat_calls(_cleanup):
    """The `ON CONFLICT (email) DO UPDATE SET email = EXCLUDED.email` clause
    only re-writes the (unchanged) email column -- a second call for the
    same email must not touch `is_active`, whatever its current value."""
    pool, emails = _cleanup
    email = _unique_email()
    emails.append(email)

    first = await check_active(pool, email)
    second = await check_active(pool, email)

    assert (first, second) == (True, True)
    row = await pool.fetchval(
        "SELECT count(*) FROM authorized_users WHERE email = $1", email
    )
    assert row == 1, "a repeat first-sight call must never create a duplicate row for the same email"


@pytest.mark.asyncio
async def test_check_active_blocks_immediately_after_deactivation(_cleanup):
    """PRD 1: 'setting is_active = false blocks that account on the next
    request ... deactivation takes effect immediately, not only at the
    next sign-in' -- simulated here as an operator UPDATE between two
    `check_active` calls, mirroring the mid-session revocation PRD 1
    describes (no new sign-in happens in between)."""
    pool, emails = _cleanup
    email = _unique_email()
    emails.append(email)

    await check_active(pool, email)  # first sight: self-registers active
    await pool.execute(
        "UPDATE authorized_users SET is_active = FALSE, deactivated_at = NOW(), "
        "deactivated_by = 'sdet-test' WHERE email = $1",
        email,
    )

    result = await check_active(pool, email)

    assert result is False, "a deactivated account must be denylisted on its very next check"


@pytest.mark.asyncio
async def test_check_active_deactivation_is_soft_row_survives(_cleanup):
    """PRD 1: 'Deactivation is soft (toggle the flag), never delete --
    preserves audit history.' A denylist implemented by deleting the row
    would also violate 'Absence of a row is not a block' by silently
    re-admitting the user on their next request (self-registration would
    fire again and default them back to active)."""
    pool, emails = _cleanup
    email = _unique_email()
    emails.append(email)

    await check_active(pool, email)
    await pool.execute(
        "UPDATE authorized_users SET is_active = FALSE WHERE email = $1", email
    )
    await check_active(pool, email)

    row = await _row(pool, email)
    assert row is not None, "deactivation must never delete the row -- it must remain for audit history"
    assert row["is_active"] is False


@pytest.mark.asyncio
async def test_check_active_reflects_reactivation(_cleanup):
    """Deactivation is a soft, reversible toggle -- an operator flipping
    `is_active` back to true must be reflected on the next check without
    requiring a fresh self-registration."""
    pool, emails = _cleanup
    email = _unique_email()
    emails.append(email)

    await check_active(pool, email)
    await pool.execute(
        "UPDATE authorized_users SET is_active = FALSE WHERE email = $1", email
    )
    assert await check_active(pool, email) is False

    await pool.execute(
        "UPDATE authorized_users SET is_active = TRUE, deactivated_at = NULL, "
        "deactivated_by = NULL WHERE email = $1",
        email,
    )

    assert await check_active(pool, email) is True
