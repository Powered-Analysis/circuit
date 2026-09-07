"""
delete_user_data(user_id) (PRD 9 §"Data deletion (Q9-1 / Q9-2)") — falsifying
tests written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd9_data_logging_privacy.md, §"Data
deletion (Q9-1 / Q9-2)":
  "Deletion scope is 'everything except my email': `submissions` + all linked
  child rows (`submission_text`, `submission_attachments`, `context_log`,
  `critique_log`, `reviewer_log`, `chat_log`, `user_feedback`) + Storage files
  (uploaded attachments and the pre-rendered report HTML). The user's email is
  retained as a deleted-user audit record; all other data is removed. The
  mechanism is a server-side `delete_user_data(user_id)` function."

There is no closing issue with acceptance criteria for this function: it
lands as one self-scoped slice of #18 (which the PR references but does not
close; #18 was re-groomed to track only the follow-on retention-scrub work).
PRD 9 line 243 is therefore the sole governing spec, together with the public
interfaces the diff exposes: `app.data_deletion.delete_user_data(pool,
user_id) -> DeletionResult` (fields `submissions_deleted`,
`attachments_deleted`, `reports_deleted`, `storage_failures`),
`app.db.repos.data_deletion.{list_deletion_targets, delete_user_submissions}`,
`app.storage.{delete_attachment, delete_report_html}`, and
`scripts/delete_user_data.py`'s `[--dry-run] <user_id>` CLI contract.

Mocked at the repo-function boundary (`list_deletion_targets`,
`delete_user_submissions`) and the Storage-call boundary (`delete_attachment`,
`delete_report_html`) — no real Postgres pool available to this suite, same
convention as `test_rate_limit_dispatch.py` / `test_feedback_endpoint.py`.
The actual `ON DELETE CASCADE` wiring in schema.sql is checked directly
against the PRD's named table list, since that's the one part of the deletion
contract these mocks can't exercise.
"""
from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.data_deletion import DeletionResult, delete_user_data
from scripts.delete_user_data import _parse_args

# PRD 9's exact deletion-scope table list (submissions itself deleted
# directly; these are the "linked child rows" that must cascade from it).
_PRD9_CASCADE_CHILD_TABLES = [
    "submission_text",
    "submission_attachments",
    "context_log",
    "critique_log",
    "reviewer_log",
    "chat_log",
    "user_feedback",
]


def _schema_sql() -> str:
    path = Path(__file__).resolve().parents[1] / "app" / "db" / "schema.sql"
    return path.read_text()


@pytest.mark.parametrize("table", _PRD9_CASCADE_CHILD_TABLES)
def test_prd9_deletion_scope_tables_cascade_from_submissions(table):
    """Every table PRD 9 names as in-scope for delete_user_data must actually
    cascade-delete when its parent `submissions` row is deleted — the whole
    mechanism (`DELETE FROM submissions WHERE user_id = $1`) relies on this."""
    schema = _schema_sql()
    table_match = re.search(rf"CREATE TABLE IF NOT EXISTS {table}\s*\((.*?)\n\);", schema, re.DOTALL)
    assert table_match, f"table {table!r} not found in schema.sql"
    body = table_match.group(1)
    assert re.search(r"REFERENCES\s+submissions\s*\(\s*request_id\s*\)\s+ON DELETE CASCADE", body), (
        f"{table} must have a request_id FK to submissions(request_id) ON DELETE CASCADE "
        "per PRD 9's delete_user_data deletion scope"
    )


async def _drive(
    attachment_keys,
    request_ids,
    submissions_deleted,
    attachment_delete_results=None,
    report_delete_results=None,
) -> DeletionResult:
    user_id = uuid4()
    pool = object()  # never touched directly; both repo calls are mocked

    attachment_delete_results = attachment_delete_results or {k: True for k in attachment_keys}
    report_delete_results = report_delete_results or {r: True for r in request_ids}

    with (
        patch(
            "app.data_deletion.list_deletion_targets",
            AsyncMock(return_value=(attachment_keys, request_ids)),
        ),
        patch(
            "app.data_deletion.delete_user_submissions",
            AsyncMock(return_value=submissions_deleted),
        ) as mock_delete_submissions,
        patch(
            "app.data_deletion.storage.delete_attachment",
            AsyncMock(side_effect=lambda key: attachment_delete_results[key]),
        ),
        patch(
            "app.data_deletion.storage.delete_report_html",
            AsyncMock(side_effect=lambda rid: report_delete_results[rid]),
        ),
    ):
        result = await delete_user_data(pool, user_id)
        assert mock_delete_submissions.await_count == 1
    return result


async def test_delete_user_data_counts_all_targets_on_full_success():
    keys = ["r1/0_a.png", "r1/1_b.csv"]
    request_ids = [uuid4(), uuid4()]
    result = await _drive(keys, request_ids, submissions_deleted=1)
    assert result == DeletionResult(
        submissions_deleted=1,
        attachments_deleted=2,
        reports_deleted=2,
        storage_failures=0,
    )


async def test_delete_user_data_storage_failures_never_block_db_deletion():
    """PRD 9's mechanism is the DB deletion; Storage cleanup is best-effort.
    If every Storage call fails, `delete_user_submissions` must still run and
    its result must still be reported — a Storage outage cannot leave a
    'delete my data' request stuck half-done."""
    keys = ["r1/0_a.png"]
    request_ids = [uuid4()]
    result = await _drive(
        keys,
        request_ids,
        submissions_deleted=1,
        attachment_delete_results={keys[0]: False},
        report_delete_results={request_ids[0]: False},
    )
    assert result.submissions_deleted == 1
    assert result.attachments_deleted == 0
    assert result.reports_deleted == 0
    assert result.storage_failures == 2


async def test_delete_user_data_empty_user_still_invokes_db_delete():
    """A user_id with no submissions is a valid, non-error input — the
    function must not short-circuit before calling delete_user_submissions."""
    result = await _drive([], [], submissions_deleted=0)
    assert result == DeletionResult(
        submissions_deleted=0,
        attachments_deleted=0,
        reports_deleted=0,
        storage_failures=0,
    )


async def test_delete_user_data_reads_targets_before_deleting_submissions():
    """list_deletion_targets must run before delete_user_submissions: once the
    submissions row is gone, ON DELETE CASCADE has already removed the
    submission_attachments rows the Storage keys live on, so reading them
    afterward would silently drop every Storage object from the deletion."""
    user_id = uuid4()
    pool = object()
    call_order = []

    async def _fake_list_targets(_pool, _user_id):
        call_order.append("list_deletion_targets")
        return ([], [])

    async def _fake_delete_submissions(_pool, _user_id):
        call_order.append("delete_user_submissions")
        return 0

    with (
        patch("app.data_deletion.list_deletion_targets", _fake_list_targets),
        patch("app.data_deletion.delete_user_submissions", _fake_delete_submissions),
    ):
        await delete_user_data(pool, user_id)

    assert call_order == ["list_deletion_targets", "delete_user_submissions"]


# ── scripts/delete_user_data.py CLI contract ────────────────────────────────


def test_cli_parses_bare_user_id_as_non_dry_run():
    user_id = uuid4()
    parsed_id, dry_run = _parse_args([str(user_id)])
    assert parsed_id == user_id
    assert dry_run is False


@pytest.mark.parametrize("argv_builder", [
    lambda uid: ["--dry-run", str(uid)],
    lambda uid: [str(uid), "--dry-run"],
])
def test_cli_dry_run_flag_detected_regardless_of_position(argv_builder):
    user_id = uuid4()
    parsed_id, dry_run = _parse_args(argv_builder(user_id))
    assert parsed_id == user_id
    assert dry_run is True


def test_cli_rejects_non_uuid_user_id():
    with pytest.raises(SystemExit) as exc_info:
        _parse_args(["not-a-uuid"])
    assert exc_info.value.code == 2


@pytest.mark.parametrize("argv", [[], ["--dry-run"], [str(uuid4()), str(uuid4())]])
def test_cli_rejects_wrong_positional_arg_count(argv):
    with pytest.raises(SystemExit) as exc_info:
        _parse_args(argv)
    assert exc_info.value.code == 2
