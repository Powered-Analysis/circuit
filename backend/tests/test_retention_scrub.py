"""
The 90-day retention scrub, `app.retention.scrub_expired_submissions`
(PRD 9 §Data Retention) — a discrepancy the V&V audit verified directly in
code (issue #213, a CPO beta-blocker decided 2026-09-13: "if we promise a
90-day deletion we must incorporate one"), fixed on `main` in PR #230.

Governing spec (refs/circuit-prds/v1/prd9_data_logging_privacy.md):
  - The disclosure copy users acknowledge: "Circuit stores your data, the
    written feedback Circuit generates about it..., and any follow-up chat
    messages for up to 90 days, after which this data is permanently
    deleted."
  - "The window is 90 days from submission date... permanent deletion (not
    anonymization)."
  - Per-table scope: `submissions.rejection_message`, `submission_text.
    input_text`, attachment `storage_url`/`original_filename` (+ the Storage
    object itself), `context_log`/`reviewer_log`'s `reasoning_summary`/
    `thinking_summary` (+ `extracted_context`/`findings`), and `chat_log.
    content` are nulled; the `submissions`/`context_log`/`reviewer_log`/
    `chat_log` rows themselves, `critique_log`, `user_feedback`, and the
    report HTML in Storage are all preserved (class-3 summary data, or a
    distinct user-triggered deletion path this scrub never touches).

Before the fix, no rolling scrub existed anywhere in `app/` or `scripts/`,
so the 90-day promise was unenforced.

Requires a live Postgres (`pool_or_skip`, `tests/conftest.py`) — the behavior
under test is Postgres's own `WHERE submitted_at < cutoff` evaluation across
six tables, not any Python branch a mock could stand in for. `app.storage.
delete_attachment` (an external Supabase Storage call) is mocked at its call
boundary, never deeper.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app import retention as retention_mod
from tests.conftest import pool_or_skip

pytestmark = pytest.mark.db


def _storage_key(request_id) -> str:
    return f"attachments/{request_id}.csv"


async def _seed_submission(pool, request_id, *, submitted_at):
    """Seeds one submission with a row in every table the scrub touches
    (attachment, context_log, reviewer_log, chat_log) plus the two exempt
    tables (critique_log, user_feedback), all with non-null content."""
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO submissions (request_id, submitted_at, rejection_message) VALUES ($1, $2, $3)",
            request_id, submitted_at, "stale rejection copy",
        )
        await conn.execute(
            "INSERT INTO submission_text (request_id, input_text) VALUES ($1, $2)",
            request_id, "the submitted analysis text",
        )
        await conn.execute(
            """
            INSERT INTO submission_attachments
                (request_id, attachment_type, storage_url, original_filename, mime_type, size_bytes, position)
            VALUES ($1, 'report', $2, 'report.csv', 'text/csv', 100, 0)
            """,
            request_id, _storage_key(request_id),
        )
        await conn.execute(
            """
            INSERT INTO context_log
                (request_id, context_approved, extracted_context, reasoning_summary, thinking_summary,
                 status, started_at, completed_at, latency_ms, reviewer_backend)
            VALUES ($1, TRUE, '{"analysis_domain": "marketing"}', 'ok', 'thinking...', 'success',
                    NOW(), NOW(), 1, 'test')
            """,
            request_id,
        )
        await conn.execute(
            """
            INSERT INTO reviewer_log
                (request_id, category, status, findings, reasoning_summary, thinking_summary,
                 started_at, completed_at, latency_ms, reviewer_backend)
            VALUES ($1, 'measurement', 'no_findings', '[]', 'ok', 'thinking...', NOW(), NOW(), 1, 'test')
            """,
            request_id,
        )
        await conn.execute(
            "INSERT INTO chat_log (request_id, turn_index, role, content) VALUES ($1, 0, 'user', 'a chat message')",
            request_id,
        )
        await conn.execute(
            "INSERT INTO critique_log (request_id, status, verdict, finding_count, highest_severity) "
            "VALUES ($1, 'complete', 'good_to_go', 1, 'standard')",
            request_id,
        )
        await conn.execute(
            "INSERT INTO user_feedback (request_id, target_type, reviewer_category, finding_index, vote) "
            "VALUES ($1, 'finding', 'measurement', 0, 'up')",
            request_id,
        )


async def _row(pool, table, request_id):
    return await pool.fetchrow(f"SELECT * FROM {table} WHERE request_id = $1", request_id)  # noqa: S608 -- table is a fixed literal from this file, never user input


@pytest.fixture
async def _cleanup():
    pool = await pool_or_skip()
    request_ids: list = []
    yield pool, request_ids
    if request_ids:
        await pool.execute("DELETE FROM submissions WHERE request_id = ANY($1::uuid[])", request_ids)


@pytest.mark.asyncio
async def test_scrub_nulls_expired_content_preserves_metadata_and_exempt_tables_and_is_idempotent(_cleanup):
    pool, request_ids = _cleanup
    now = datetime(2026, 9, 14, tzinfo=timezone.utc)
    expired_id, fresh_id = uuid4(), uuid4()
    request_ids += [expired_id, fresh_id]

    await _seed_submission(pool, expired_id, submitted_at=now - timedelta(days=91))
    await _seed_submission(pool, fresh_id, submitted_at=now - timedelta(days=10))

    with patch.object(retention_mod.storage, "delete_attachment", AsyncMock(return_value=True)) as delete_mock:
        result = await retention_mod.scrub_expired_submissions(pool, older_than_days=90, now=now)

    delete_mock.assert_awaited_once_with(_storage_key(expired_id))
    assert result.submissions_in_scope == 1
    assert result.attachments_scrubbed == 1
    assert result.reviewer_rows_scrubbed == 1
    assert result.chat_messages_scrubbed == 1
    assert result.storage_failures == 0

    expired = {
        table: await _row(pool, table, expired_id)
        for table in (
            "submissions", "submission_text", "submission_attachments", "context_log",
            "reviewer_log", "chat_log", "critique_log", "user_feedback",
        )
    }

    # class-1 content: nulled
    assert expired["submissions"]["rejection_message"] is None
    assert expired["submission_text"]["input_text"] is None
    assert expired["submission_attachments"]["storage_url"] is None
    assert expired["submission_attachments"]["original_filename"] is None
    assert expired["context_log"]["extracted_context"] is None
    assert expired["context_log"]["reasoning_summary"] is None
    assert expired["context_log"]["thinking_summary"] is None
    assert expired["reviewer_log"]["findings"] is None
    assert expired["reviewer_log"]["reasoning_summary"] is None
    assert expired["reviewer_log"]["thinking_summary"] is None
    assert expired["chat_log"]["content"] is None

    # class-3 metadata: preserved, and the rows themselves are not deleted
    assert expired["context_log"]["context_approved"] is True
    assert expired["reviewer_log"]["status"] == "no_findings"
    assert expired["chat_log"]["turn_index"] == 0
    assert expired["chat_log"]["role"] == "user"

    # exempt tables: untouched
    assert expired["critique_log"]["verdict"] == "good_to_go"
    assert expired["critique_log"]["finding_count"] == 1
    assert expired["user_feedback"]["vote"] == "up"

    # the fresh (not-yet-expired) submission is wholly untouched
    fresh_text = await _row(pool, "submission_text", fresh_id)
    fresh_attachment = await _row(pool, "submission_attachments", fresh_id)
    fresh_chat = await _row(pool, "chat_log", fresh_id)
    assert fresh_text["input_text"] is not None
    assert fresh_attachment["storage_url"] is not None
    assert fresh_chat["content"] is not None

    # idempotent (PRD 9): re-running against already-scrubbed rows is a no-op
    with patch.object(retention_mod.storage, "delete_attachment", AsyncMock(return_value=True)) as delete_mock_2:
        second = await retention_mod.scrub_expired_submissions(pool, older_than_days=90, now=now)

    delete_mock_2.assert_not_awaited()
    assert second.attachments_scrubbed == 0
    assert second.reviewer_rows_scrubbed == 0
    assert second.chat_messages_scrubbed == 0


@pytest.mark.asyncio
async def test_scrub_cutoff_is_strictly_older_than_ninety_days_not_inclusive(_cleanup):
    """PRD 9: 'the window is 90 days from submission date.' A submission that
    is exactly 90 days old today has not yet crossed the boundary -- only
    strictly-older submissions are in scope."""
    pool, request_ids = _cleanup
    now = datetime(2026, 9, 14, tzinfo=timezone.utc)
    exactly_90_id, just_over_90_id = uuid4(), uuid4()
    request_ids += [exactly_90_id, just_over_90_id]

    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO submissions (request_id, submitted_at) VALUES ($1, $2)",
            exactly_90_id, now - timedelta(days=90),
        )
        await conn.execute(
            "INSERT INTO submissions (request_id, submitted_at) VALUES ($1, $2)",
            just_over_90_id, now - timedelta(days=90, seconds=1),
        )
        await conn.execute(
            "INSERT INTO submission_text (request_id, input_text) VALUES ($1, 'text'), ($2, 'text')",
            exactly_90_id, just_over_90_id,
        )

    with patch.object(retention_mod.storage, "delete_attachment", AsyncMock(return_value=True)):
        result = await retention_mod.scrub_expired_submissions(pool, older_than_days=90, now=now)

    assert result.submissions_in_scope == 1
    exactly_90 = await pool.fetchval(
        "SELECT input_text FROM submission_text WHERE request_id = $1", exactly_90_id
    )
    just_over_90 = await pool.fetchval(
        "SELECT input_text FROM submission_text WHERE request_id = $1", just_over_90_id
    )
    assert exactly_90 is not None, "exactly 90 days old must NOT yet be in scope (boundary is strict <)"
    assert just_over_90 is None, "90 days + 1 second old must be in scope"
