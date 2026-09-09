"""Server-side delete_user_data(user_id) — the full-data-deletion primitive (PRD 9 Q9-1/Q9-2).

Deletion scope is "everything except my email": a user's submissions plus every
row that cascades from them, plus the Storage objects those rows reference.
`user_profiles`, `rate_limits`, and `authorized_users` are deliberately left
alone — the retained email is the "minimal record that the account existed"
referenced by the in-product disclosure copy.

v1 deletion is self-service: the authenticated `DELETE /api/account/data`
endpoint (`app/api/account.py`) calls this directly when a user uses the
"delete my data" control in settings (PRD 10 settings). `scripts/delete_user_data.py`
remains available as an operator/support fallback. The function is written as
a standalone, idempotent-on-DB-state primitive so either caller can invoke it
safely.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from uuid import UUID

import asyncpg

from app import storage
from app.db.repos.data_deletion import delete_user_submissions, list_deletion_targets

logger = logging.getLogger(__name__)


@dataclass
class DeletionResult:
    submissions_deleted: int
    attachments_deleted: int
    reports_deleted: int
    storage_failures: int


async def delete_user_data(pool: asyncpg.Pool, user_id: UUID) -> DeletionResult:
    """Deletes all of a user's data except the retained account/email record.

    Storage deletion is best-effort and never blocks the DB deletion: the
    database is the source of truth, and a Storage outage must not leave a
    "delete my data" request stuck half-done. Storage failures are counted and
    logged for operator follow-up rather than raised.
    """
    attachment_keys, request_ids = await list_deletion_targets(pool, user_id)

    attachments_deleted = 0
    reports_deleted = 0
    storage_failures = 0

    for key in attachment_keys:
        if await storage.delete_attachment(key):
            attachments_deleted += 1
        else:
            storage_failures += 1
            logger.warning("delete_user_data: failed to delete attachment (user_id=%s, key=%s)", user_id, key)

    # Attempt a report-HTML delete for every submission, not just ones that
    # produced a report. A Gate-1/context-rejected submission never wrote report
    # HTML, so its delete 404s and is counted as success (see _delete_object) —
    # a wasted round-trip, but deleting unconditionally guarantees no report HTML
    # is ever left orphaned in Storage, which matters far more here than a tidy
    # count. `reports_deleted` is therefore a delete-attempt count, not a
    # reports-that-existed count.
    for request_id in request_ids:
        if await storage.delete_report_html(request_id):
            reports_deleted += 1
        else:
            storage_failures += 1
            logger.warning(
                "delete_user_data: failed to delete report html (user_id=%s, request_id=%s)",
                user_id, request_id,
            )

    submissions_deleted = await delete_user_submissions(pool, user_id)

    result = DeletionResult(
        submissions_deleted=submissions_deleted,
        attachments_deleted=attachments_deleted,
        reports_deleted=reports_deleted,
        storage_failures=storage_failures,
    )
    logger.info(
        "delete_user_data complete (user_id=%s): submissions_deleted=%d, "
        "attachments_deleted=%d, reports_deleted=%d, storage_failures=%d",
        user_id,
        result.submissions_deleted,
        result.attachments_deleted,
        result.reports_deleted,
        result.storage_failures,
    )
    return result
