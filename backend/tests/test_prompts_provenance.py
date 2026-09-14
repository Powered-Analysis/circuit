"""
The content-addressed `prompts` provenance registry (PRD 9 / PRD 7; tech spec
Logging Schema), added in PR #244 to close issue #214: "schema.sql declares
no `prompts` table, so the 12-char prompt_hash stored on reviewer_log/
context_log dereferences to nothing." This file supersedes the self-clearing
discrepancy pin `test_open_discrepancies.py::
test_prompts_provenance_registry_is_declared_in_schema`, which the fix has
now made XPASS (a hard failure under strict=True) -- de-pinned there,
replaced here with the real behavioral coverage its own docstring called for.

Governing spec (refs/circuit-prds/v1/technical_architecture_spec.md
§Logging Schema):
  - `prompts` is a standalone content-addressed registry, keyed by
    prompt_hash (not request_id) -- not a child of `submissions`.
  - Columns: prompt_hash (PK), reviewer_category, system_prompt_text,
    user_template_hash/user_template_text, model/effort/thinking_display/
    max_tokens (decoding config, raw), output_schema, first_seen_at.
  - reviewer_category is "Which reviewer (reviewer_log.category enum), or
    context for the context reviewer."
  - "prompts -- Preserved as-is; never scrubbed. Holds Circuit's own
    prompts, not user data" (§Retention).
  - Issue #214's fix description: "write a row on first sight of each
    assembled prompt" -- i.e. upsert-on-first-sight, not last-write-wins.

`app/dispatcher/dispatcher.py::_register_reviewer_prompts`'s own docstring
states the write is "best-effort... a registry write must never break report
delivery" -- a failure path this file also falsifies directly.

Mocking boundary: `app.db.repos.prompts.upsert_prompt` for the dispatcher
wiring tests (the call boundary the dispatcher actually crosses); real
Postgres (`pool_or_skip`) for the registry's own insert/dedupe/retention-
exemption behavior, which lives in Postgres's `ON CONFLICT` evaluation, not
any Python branch a mock could stand in for.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest

from app import retention as retention_mod
from app.db.repos.prompts import upsert_prompt
from app.dispatcher import dispatcher as dispatcher_mod
from app.dispatcher.session_store import SessionStore
from app.models.input import RawSubmissionInput
from app.models.output import (
    ContextReviewerResult,
    ContextStatus,
    PromptProvenance,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
)
from tests.conftest import pool_or_skip

_SCHEMA_SQL = (Path(__file__).resolve().parents[1] / "app" / "db" / "schema.sql").read_text()

_REQUIRED_PROMPTS_COLUMNS = {
    "prompt_hash", "reviewer_category", "system_prompt_text", "user_template_hash",
    "user_template_text", "model", "effort", "thinking_display", "max_tokens",
    "output_schema", "first_seen_at",
}


def _table_body(table_name: str) -> str:
    match = re.search(
        rf"CREATE TABLE IF NOT EXISTS {re.escape(table_name)} \((.*?)\n\);",
        _SCHEMA_SQL, re.DOTALL,
    )
    assert match, f"no `CREATE TABLE IF NOT EXISTS {table_name} (...)` found in schema.sql"
    return match.group(1)


def _column_names(table_body: str) -> set[str]:
    return {
        line.strip().split()[0]
        for line in table_body.splitlines()
        if line.strip() and not line.strip().upper().startswith(
            ("--", "PRIMARY KEY", "UNIQUE", "FOREIGN KEY", "CONSTRAINT")
        )
    }


def _sql_enum_values(type_name: str) -> set[str]:
    match = re.search(
        rf"CREATE TYPE {re.escape(type_name)} AS ENUM \((.*?)\)\s*;",
        _SCHEMA_SQL, re.DOTALL,
    )
    assert match, f"no `CREATE TYPE {type_name} AS ENUM (...)` found in schema.sql"
    return set(re.findall(r"'([^']*)'", match.group(1)))


# ── Schema structure (no DB needed) ─────────────────────────────────────────

def test_prompts_table_declares_all_spec_columns():
    columns = _column_names(_table_body("prompts"))
    missing = _REQUIRED_PROMPTS_COLUMNS - columns
    assert not missing, f"prompts table is missing spec'd columns: {missing}"


def test_prompts_table_prompt_hash_is_primary_key():
    body = _table_body("prompts")
    assert re.search(r"prompt_hash\s+TEXT\s+PRIMARY KEY", body), (
        "tech spec: prompt_hash is the PK of the standalone content-addressed registry"
    )


def test_prompts_table_is_standalone_not_linked_to_submissions_by_request_id():
    """Tech spec: 'a standalone content-addressed registry ... not a child of
    submissions' -- keyed by prompt_hash, not request_id."""
    body = _table_body("prompts")
    assert "request_id" not in body
    assert "REFERENCES submissions" not in body


def test_prompt_reviewer_category_enum_matches_reviewer_categories_plus_context():
    """Tech spec: prompts.reviewer_category is 'Which reviewer (reviewer_log.category
    enum), or context for the context reviewer' -- the 7 critique categories plus the
    literal 'context'."""
    sql_values = _sql_enum_values("prompt_reviewer_category")
    expected = {c.value for c in ReviewerCategory} | {"context"}
    assert sql_values == expected


# ── Real-DB behavior: insert, first-sight dedup, retention exemption ───────

@pytest.fixture
async def _cleanup():
    pool = await pool_or_skip()
    hashes: list[str] = []
    yield pool, hashes
    if hashes:
        await pool.execute("DELETE FROM prompts WHERE prompt_hash = ANY($1::text[])", hashes)


def _provenance(prompt_hash: str, **overrides) -> PromptProvenance:
    defaults = dict(
        prompt_hash=prompt_hash,
        reviewer_category="measurement",
        system_prompt_text="original prompt text",
        user_template_hash="orig-template-hash",
        user_template_text="orig template",
        model="claude-sonnet-5",
        effort="high",
        thinking_display="summarized",
        max_tokens=8000,
        output_schema={"type": "object"},
    )
    defaults.update(overrides)
    return PromptProvenance(**defaults)


@pytest.mark.db
async def test_upsert_prompt_inserts_new_row_with_all_fields(_cleanup):
    pool, hashes = _cleanup
    prompt_hash = f"test{uuid4().hex[:8]}"
    hashes.append(prompt_hash)
    prov = _provenance(prompt_hash)

    await upsert_prompt(pool, prov)

    row = await pool.fetchrow("SELECT * FROM prompts WHERE prompt_hash = $1", prompt_hash)
    assert row is not None
    assert row["reviewer_category"] == "measurement"
    assert row["system_prompt_text"] == prov.system_prompt_text
    assert row["user_template_hash"] == "orig-template-hash"
    assert row["model"] == "claude-sonnet-5"
    assert row["effort"] == "high"
    assert row["thinking_display"] == "summarized"
    assert row["max_tokens"] == 8000
    assert row["first_seen_at"] is not None


@pytest.mark.db
async def test_upsert_prompt_is_first_sight_only_second_write_does_not_overwrite(_cleanup):
    """Issue #214: 'write a row on first sight of each assembled prompt' --
    upsert-on-first-sight, not last-write-wins. Content-addressing only holds
    if a second write under the same hash (e.g. a config drift the hash
    doesn't cover) can never clobber the original."""
    pool, hashes = _cleanup
    prompt_hash = f"test{uuid4().hex[:8]}"
    hashes.append(prompt_hash)

    await upsert_prompt(pool, _provenance(prompt_hash))
    first_seen = await pool.fetchval(
        "SELECT first_seen_at FROM prompts WHERE prompt_hash = $1", prompt_hash
    )

    await upsert_prompt(pool, _provenance(
        prompt_hash,
        system_prompt_text="CHANGED prompt text -- must never land",
        model="claude-opus-5",
        max_tokens=1,
    ))

    row = await pool.fetchrow("SELECT * FROM prompts WHERE prompt_hash = $1", prompt_hash)
    assert row["system_prompt_text"] == "original prompt text", (
        "a second upsert_prompt() call under the same prompt_hash overwrote the "
        "first-seen row -- this must be ON CONFLICT DO NOTHING, not DO UPDATE"
    )
    assert row["model"] == "claude-sonnet-5"
    assert row["max_tokens"] == 8000
    assert row["first_seen_at"] == first_seen


@pytest.mark.db
async def test_prompts_table_exempt_from_retention_scrub(_cleanup):
    """Tech spec §Retention: 'prompts -- Preserved as-is; never scrubbed.
    Holds Circuit's own prompts, not user data.' Seed a `prompts` row and an
    unrelated, long-expired submission, run the scrub, and confirm the
    prompts row survives untouched -- it holds no request_id for the scrub's
    per-table SQL to key off in the first place."""
    pool, hashes = _cleanup
    prompt_hash = f"test{uuid4().hex[:8]}"
    hashes.append(prompt_hash)
    await upsert_prompt(pool, _provenance(prompt_hash, system_prompt_text="an old prompt, seen long ago"))

    now = datetime(2026, 9, 14, tzinfo=timezone.utc)
    request_id = uuid4()
    await pool.execute(
        "INSERT INTO submissions (request_id, submitted_at) VALUES ($1, $2)",
        request_id, now - timedelta(days=200),
    )
    try:
        with patch.object(retention_mod.storage, "delete_attachment", AsyncMock(return_value=True)):
            await retention_mod.scrub_expired_submissions(pool, older_than_days=90, now=now)

        row = await pool.fetchrow("SELECT * FROM prompts WHERE prompt_hash = $1", prompt_hash)
        assert row is not None
        assert row["system_prompt_text"] == "an old prompt, seen long ago"
    finally:
        await pool.execute("DELETE FROM submissions WHERE request_id = $1", request_id)


# ── Dispatcher wiring: best-effort write, registered for every reviewer ────

def _make_input() -> RawSubmissionInput:
    return RawSubmissionInput(
        request_id=uuid4(),
        user_id=None,
        pasted_text="A perfectly ordinary pasted analysis, well over the minimum length.",
    )


def _approved_context_result() -> ContextReviewerResult:
    return ContextReviewerResult(
        context_approved=True,
        analysis_domain="marketing",
        analysis_type="A/B test",
        reasoning_summary="stubbed for test",
        review_notices=[],
        status=ContextStatus.success,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )


def _clean_result(category: ReviewerCategory) -> ReviewerResult:
    return ReviewerResult(
        category=category,
        status=ReviewerStatus.no_findings,
        findings=[],
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )


async def _reviewer_fn(category, reviewer, inp, timeout_s):
    return _clean_result(category)


async def _run_dispatch_to_completion() -> list[str]:
    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "write_context_log", AsyncMock()), \
         patch.object(
             dispatcher_mod, "_run_context_reviewer_with_timeout",
             AsyncMock(return_value=_approved_context_result()),
         ), \
         patch.object(dispatcher_mod, "create_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "write_reviewer_log", AsyncMock()), \
         patch.object(dispatcher_mod, "_run_reviewer_with_timeout", _reviewer_fn), \
         patch.object(dispatcher_mod, "finalize_critique_log", AsyncMock()), \
         patch.object(dispatcher_mod, "render_report_html", Mock(return_value="<html></html>")), \
         patch.object(dispatcher_mod, "upload_report_html", AsyncMock(return_value=None)), \
         patch.object(dispatcher_mod, "notifier", Mock()), \
         patch.object(dispatcher_mod, "session_store", SessionStore()):
        return [chunk async for chunk in dispatcher_mod.dispatch(_make_input(), pool=None)]


async def test_register_reviewer_prompts_is_best_effort_and_never_raises():
    """dispatcher.py's own contract for _register_reviewer_prompts: 'a registry
    write must never break report delivery -- same best-effort rationale as
    report-HTML persistence.' A failing upsert must be swallowed, not raised."""
    fake_reviewer = Mock()
    fake_reviewer.prompt_provenance.return_value = _provenance("deadbeef1234")

    with patch.object(dispatcher_mod, "upsert_prompt", AsyncMock(side_effect=RuntimeError("db exploded"))):
        await dispatcher_mod._register_reviewer_prompts(Mock(), [fake_reviewer])


async def test_full_dispatch_registers_provenance_for_context_and_all_seven_critique_reviewers():
    """Issue #214: a row is written 'on first sight of each assembled prompt' --
    the dispatcher must actually call the registry once for the context
    reviewer and once per critique category, not just for a subset."""
    upsert_mock = AsyncMock()

    with patch.object(dispatcher_mod, "upsert_prompt", upsert_mock):
        chunks = await _run_dispatch_to_completion()

    assert chunks, "dispatch should still complete and yield its normal SSE events"
    recorded_categories = {call.args[1].reviewer_category for call in upsert_mock.await_args_list}
    assert recorded_categories == {c.value for c in ReviewerCategory} | {"context"}
    assert upsert_mock.await_count == 8
