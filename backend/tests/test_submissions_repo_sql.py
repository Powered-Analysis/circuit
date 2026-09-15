"""
`submissions`' repo-layer SQL (PRD 10 § Report Recovery) -- falsifying tests
written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd10_web_application_ui.md, § Report
Recovery (line 105+): "A completed report is reachable later via a stable
permalink that reuses the hashed request_id as the slug" and "each history
row offers a 'Get public link' control that mints a public share link on
demand (POST /api/reports/{request_id}/share, authenticated, owner-gated,
idempotent) ... Reports are private by default."

Governing PR: #128 ("Add in-account report history and permalink recovery"),
second commit ("Add on-demand public share links for reports") -- Nicky's
canonical decision there: "Owner mints an unguessable share_slug on demand
... (idempotent; 404 not 403 on a non-owner...)". Issue #23 is the closing
issue for the PRD 10 frontend slice this backend surface supports.

Public interface under test: `app.db.repos.submissions.create_submission`,
`get_submission_owner`, `get_or_create_share_slug`,
`get_request_id_for_share_slug`, and `mark_gate1_rejected` -- all direct
`asyncpg.Pool` SQL, against the real `submissions` / `submission_text`
tables in `app/db/schema.sql`.

Also covers issue #88 ("Remove hardcoded `model_version`"), landed directly
to `main` in commit d88bfee: `model_version` must be sourced from
`settings.reviewer_model` "so changing that one setting moves both the
running model and the logged value together" -- not a hardcoded literal
independent of config.

`test_report_recovery_sharing.py` already covers `app/api/reports.py`'s
routes, but mocks every one of these repo functions at their call boundary
(its own docstring says so explicitly) -- so the actual SQL these functions
run has zero coverage anywhere in the suite before this file. In particular,
`get_or_create_share_slug`'s own docstring states a precise, falsifiable
concurrency contract: "The SELECT ... FOR UPDATE serializes concurrent first-
share clicks so two slugs are never minted for one report" -- a claim that
can only be checked against a real Postgres transaction, not a mock.

Requires a live Postgres reachable via `DATABASE_URL`, reusing conftest.py's
`pool_or_skip` convention (test_reviewer_log_error_detail_upsert.py,
test_rate_limit_atomic_sql.py, test_authorized_users_denylist_sql.py).
Skips (not fails) when no such Postgres is reachable.
"""
from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest

from app.config import settings
from app.db.repos.submissions import (
    create_submission,
    get_or_create_share_slug,
    get_request_id_for_share_slug,
    get_submission_owner,
    mark_gate1_rejected,
)
from app.models.input import RawSubmissionInput
from tests.conftest import pool_or_skip

# Behavior under test lives in Postgres's own SQL evaluation, so it runs against a
# real database (circuit-ci in CI, issue #70), not a mock. See conftest.pool_or_skip.
pytestmark = pytest.mark.db


def _input(**overrides) -> RawSubmissionInput:
    fields = dict(request_id=uuid4(), user_id=uuid4(), pasted_text="some analysis text")
    fields.update(overrides)
    return RawSubmissionInput(**fields)


@pytest.fixture
async def _cleanup():
    request_ids: list = []
    pool = await pool_or_skip()
    yield pool, request_ids
    if request_ids:
        # ON DELETE CASCADE takes submission_text with it.
        await pool.execute("DELETE FROM submissions WHERE request_id = ANY($1::uuid[])", request_ids)


# ── create_submission: ON CONFLICT DO NOTHING idempotency ───────────────────

@pytest.mark.asyncio
async def test_create_submission_persists_core_fields(_cleanup):
    pool, request_ids = _cleanup
    inp = _input(capture_source="web_form", harness_run_id=None)
    request_ids.append(inp.request_id)

    await create_submission(pool, inp, validated=True, app_version="deadbeef")

    row = await pool.fetchrow(
        "SELECT user_id, submission_validated, capture_source, app_version FROM submissions WHERE request_id = $1",
        inp.request_id,
    )
    assert row is not None, "create_submission must actually insert a row"
    assert row["user_id"] == inp.user_id
    assert row["submission_validated"] is True
    assert row["capture_source"] == "web_form"
    assert row["app_version"] == "deadbeef"

    text_row = await pool.fetchval(
        "SELECT input_text FROM submission_text WHERE request_id = $1", inp.request_id
    )
    assert text_row == "some analysis text", "pasted_text must land in submission_text"


@pytest.mark.asyncio
async def test_create_submission_skips_submission_text_when_no_pasted_text(_cleanup):
    pool, request_ids = _cleanup
    inp = _input(pasted_text=None)
    request_ids.append(inp.request_id)

    await create_submission(pool, inp, validated=True)

    exists = await pool.fetchval(
        "SELECT EXISTS(SELECT 1 FROM submission_text WHERE request_id = $1)", inp.request_id
    )
    assert exists is False, "an attachment-only submission must not write an empty submission_text row"


@pytest.mark.asyncio
async def test_create_submission_on_conflict_does_nothing_on_a_repeat_call(_cleanup):
    """The INSERT is `ON CONFLICT (request_id) DO NOTHING` -- a second call
    for the same request_id (e.g. a client retry after a dropped response)
    must not raise, must not duplicate the row, and must not silently
    overwrite the first call's values with the second call's."""
    pool, request_ids = _cleanup
    request_id = uuid4()
    request_ids.append(request_id)
    first = RawSubmissionInput(request_id=request_id, user_id=uuid4(), pasted_text="first text")
    second = RawSubmissionInput(request_id=request_id, user_id=uuid4(), pasted_text="second text")

    await create_submission(pool, first, validated=True)
    await create_submission(pool, second, validated=False)  # must be a no-op, not an overwrite

    count = await pool.fetchval("SELECT count(*) FROM submissions WHERE request_id = $1", request_id)
    assert count == 1, "ON CONFLICT DO NOTHING must never duplicate the row"

    row = await pool.fetchrow(
        "SELECT user_id, submission_validated FROM submissions WHERE request_id = $1", request_id
    )
    assert row["user_id"] == first.user_id, "the first call's values must win, not be clobbered by the retry"
    assert row["submission_validated"] is True

    text = await pool.fetchval("SELECT input_text FROM submission_text WHERE request_id = $1", request_id)
    assert text == "first text", "submission_text is also ON CONFLICT DO NOTHING -- the retry must not overwrite it"


@pytest.mark.asyncio
async def test_create_submission_writes_model_version_from_reviewer_model_setting(_cleanup, monkeypatch):
    """Issue #88: model_version must track settings.reviewer_model, not a
    hardcoded literal -- changing the setting must change the logged value."""
    pool, request_ids = _cleanup
    monkeypatch.setattr(settings, "reviewer_model", "test-model-xyz")
    inp = _input()
    request_ids.append(inp.request_id)

    await create_submission(pool, inp, validated=True)

    model_version = await pool.fetchval(
        "SELECT model_version FROM submissions WHERE request_id = $1", inp.request_id
    )
    assert model_version == "test-model-xyz"


# ── get_submission_owner ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_submission_owner_returns_owner_for_existing_row(_cleanup):
    pool, request_ids = _cleanup
    inp = _input()
    request_ids.append(inp.request_id)
    await create_submission(pool, inp, validated=True)

    owner = await get_submission_owner(pool, inp.request_id)

    assert owner == inp.user_id


@pytest.mark.asyncio
async def test_get_submission_owner_returns_none_for_unknown_request_id():
    pool = await pool_or_skip()
    owner = await get_submission_owner(pool, uuid4())
    assert owner is None


# ── get_or_create_share_slug: ownership gate + idempotent mint ──────────────

@pytest.mark.asyncio
async def test_share_slug_returns_none_for_unknown_request_id():
    pool = await pool_or_skip()
    result = await get_or_create_share_slug(pool, uuid4(), uuid4())
    assert result is None


@pytest.mark.asyncio
async def test_share_slug_returns_none_and_mints_nothing_for_non_owner(_cleanup):
    pool, request_ids = _cleanup
    inp = _input()
    request_ids.append(inp.request_id)
    await create_submission(pool, inp, validated=True)
    impostor = uuid4()
    assert impostor != inp.user_id

    result = await get_or_create_share_slug(pool, inp.request_id, impostor)

    assert result is None, (
        "PRD 10: sharing is owner-gated -- a caller who isn't the owner must "
        "never receive a slug, minted or otherwise"
    )
    slug_in_db = await pool.fetchval(
        "SELECT share_slug FROM submissions WHERE request_id = $1", inp.request_id
    )
    assert slug_in_db is None, "a denied non-owner request must not have a side effect of minting a slug"


@pytest.mark.asyncio
async def test_share_slug_mints_once_and_is_idempotent_for_the_owner(_cleanup):
    pool, request_ids = _cleanup
    inp = _input()
    request_ids.append(inp.request_id)
    await create_submission(pool, inp, validated=True)

    first = await get_or_create_share_slug(pool, inp.request_id, inp.user_id)
    second = await get_or_create_share_slug(pool, inp.request_id, inp.user_id)

    assert first is not None and isinstance(first, str) and first != ""
    assert second == first, "a repeated mint call for the same report must return the same slug, per PRD 10 'idempotent'"

    persisted = await pool.fetchval(
        "SELECT share_slug FROM submissions WHERE request_id = $1", inp.request_id
    )
    assert persisted == first


@pytest.mark.asyncio
async def test_share_slug_still_denies_non_owner_after_a_slug_already_exists(_cleanup):
    """A slug existing for a report must not leak it to a non-owner just
    because the owner-gate check happens to run after the mint -- the
    ownership check in the SQL (`row["user_id"] != user_id`) must fire
    before the already-set slug is ever returned."""
    pool, request_ids = _cleanup
    inp = _input()
    request_ids.append(inp.request_id)
    await create_submission(pool, inp, validated=True)
    await get_or_create_share_slug(pool, inp.request_id, inp.user_id)  # owner mints first

    impostor_result = await get_or_create_share_slug(pool, inp.request_id, uuid4())

    assert impostor_result is None


@pytest.mark.asyncio
async def test_share_slug_concurrent_first_mints_never_produce_two_different_slugs(_cleanup):
    """The function's own docstring states the contract this falsifies if
    broken: 'The SELECT ... FOR UPDATE serializes concurrent first-share
    clicks so two slugs are never minted for one report.' Firing several
    concurrent calls (real separate pooled connections via asyncio.gather,
    mirroring test_rate_limit_atomic_sql.py's concurrency convention) against
    the same never-shared-before report must yield exactly one distinct
    slug, not one per racing caller."""
    pool, request_ids = _cleanup
    inp = _input()
    request_ids.append(inp.request_id)
    await create_submission(pool, inp, validated=True)

    results = await asyncio.gather(
        *(get_or_create_share_slug(pool, inp.request_id, inp.user_id) for _ in range(5))
    )

    assert all(r is not None for r in results), f"every owner call must get a slug back, got {results!r}"
    assert len(set(results)) == 1, (
        "concurrent first-mint calls raced past the FOR UPDATE lock and "
        f"produced more than one distinct slug: {results!r}"
    )

    persisted = await pool.fetchval(
        "SELECT share_slug FROM submissions WHERE request_id = $1", inp.request_id
    )
    assert persisted == results[0]


# ── get_request_id_for_share_slug ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_request_id_for_share_slug_resolves_a_minted_slug(_cleanup):
    pool, request_ids = _cleanup
    inp = _input()
    request_ids.append(inp.request_id)
    await create_submission(pool, inp, validated=True)
    slug = await get_or_create_share_slug(pool, inp.request_id, inp.user_id)

    resolved = await get_request_id_for_share_slug(pool, slug)

    assert resolved == inp.request_id


@pytest.mark.asyncio
async def test_get_request_id_for_share_slug_returns_none_for_unknown_slug():
    pool = await pool_or_skip()
    resolved = await get_request_id_for_share_slug(pool, "not-a-real-slug")
    assert resolved is None


# ── mark_gate1_rejected ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_mark_gate1_rejected_sets_rejection_fields_and_clears_validated(_cleanup):
    pool, request_ids = _cleanup
    inp = _input()
    request_ids.append(inp.request_id)
    await create_submission(pool, inp, validated=True)  # starts out (wrongly, for the test) validated

    await mark_gate1_rejected(pool, inp.request_id, "unsupported_format", "That file type isn't supported.")

    row = await pool.fetchrow(
        "SELECT submission_validated, rejection_type, rejection_message FROM submissions WHERE request_id = $1",
        inp.request_id,
    )
    assert row["submission_validated"] is False
    assert row["rejection_type"] == "unsupported_format"
    assert row["rejection_message"] == "That file type isn't supported."
