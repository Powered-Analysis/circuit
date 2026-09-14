"""
Gate 1 rejection persistence (PRD 9 §submissions) — a discrepancy the V&V
audit verified directly in code (issue #216), fixed on `main` in PR #226:
`dispatch()` now calls `mark_gate1_rejected(pool, request_id, rejection_type,
rejection_message)` on the Gate 1 reject path, so `submissions.rejection_type`
/`rejection_message` are persisted instead of staying NULL.

Governing spec: refs/circuit-prds/v1/prd9_data_logging_privacy.md, the
`submissions` table:
  - `rejection_type` | text | "Gate 1 rejection reason (e.g., exceed_size_limit,
    blank_submission, invalid_file_type). Null if validated."
  - `rejection_message` | text | "Plain-English error returned to user on Gate
    1 rejection. Null if validated."

Before the fix, `mark_gate1_rejected` existed in `app/db/repos/submissions.py`
with its own passing repo-level test, but had no caller — the dispatcher only
ever wrote `submission_validated=False` via `create_submission`, so the
rejection reason was lost. `_gate1_validate` produces a distinct
`rejection_type` per failing check (`text_too_long`, `empty_submission`,
`too_many_attachments`, `file_too_large`, `figure_too_large`,
`unsupported_file_type`, `invalid_attachments` — app/dispatcher/dispatcher.py),
so a fix that only wires one scenario could still leave the others silently
unpersisted; this file exercises two distinct scenarios and checks the exact
values `mark_gate1_rejected` is called with, not just that it was called.

Mocked at the repo-function boundary (`create_submission`, `_persist_attachments`,
`mark_gate1_rejected`) — no real Postgres pool available to this suite, same
convention as test_rate_limit_dispatch.py.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.dispatcher import dispatcher as dispatcher_mod
from app.models.input import RawSubmissionInput


def _parse_sse(event_str: str) -> tuple[str, dict]:
    lines = event_str.strip("\n").split("\n")
    event = lines[0].removeprefix("event: ")
    data = json.loads(lines[1].removeprefix("data: "))
    return event, data


async def _dispatch_first_event(inp: RawSubmissionInput, mark_mock: AsyncMock) -> tuple[str, dict]:
    with patch.object(dispatcher_mod, "create_submission", AsyncMock()), \
         patch.object(dispatcher_mod, "_persist_attachments", AsyncMock()), \
         patch.object(dispatcher_mod, "mark_gate1_rejected", mark_mock):
        chunks = [c async for c in dispatcher_mod.dispatch(inp, pool=None)]
    assert chunks, "a Gate 1 reject must still emit an SSE error event"
    return _parse_sse(chunks[0])


@pytest.mark.asyncio
async def test_gate1_rejection_persists_rejection_type_and_message_for_a_blank_submission():
    """PRD 9: 'A Gate 1 rejection stores rejection_type and rejection_message on
    the submission row.' mark_gate1_rejected must be called with the exact
    values the caller was shown in the SSE error event, not just called at all."""
    mark_mock = AsyncMock()
    blank = RawSubmissionInput(request_id=uuid4(), user_id=None, pasted_text=None)

    event, data = await _dispatch_first_event(blank, mark_mock)

    assert event == "error"
    assert data["code"] == "empty_submission"
    mark_mock.assert_awaited_once()
    args = mark_mock.await_args.args
    assert args[1] == blank.request_id
    assert args[2] == data["code"]
    assert args[3] == data["message"]


@pytest.mark.asyncio
async def test_gate1_rejection_persists_the_scenario_specific_type_for_an_oversized_submission():
    """Same contract on a second, distinct Gate 1 rejection scenario
    (text_too_long) -- a fix that only wires the blank-submission path
    wouldn't be caught by the test above alone."""
    mark_mock = AsyncMock()
    oversized = RawSubmissionInput(request_id=uuid4(), user_id=None, pasted_text="x" * 50_001)

    event, data = await _dispatch_first_event(oversized, mark_mock)

    assert event == "error"
    assert data["code"] == "text_too_long"
    args = mark_mock.await_args.args
    assert args[1] == oversized.request_id
    assert args[2] == "text_too_long"
    assert args[3] == data["message"]
