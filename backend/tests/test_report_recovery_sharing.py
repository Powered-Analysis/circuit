"""
Report Recovery + public sharing (PRD 10 § Report Recovery) — falsifying tests
written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd10_web_application_ui.md, § Report
Recovery (line 104+): "A completed report is reachable later via a stable
permalink that reuses the hashed request_id as the slug ... serves a
pre-rendered HTML page stored in Supabase Storage" and "In-account submission
history — a light in-account view of the user's prior submissions/reports ...
each linking to its stored report page."

Governing issue: #23 ("C13: Frontend 4 - chat, history, account settings"),
whose 2026-09-07 comment splits out report-recovery/history as the scope of
PR #128 ("Add in-account report history and permalink recovery"). That PR's
backend surface — `app/api/reports.py` (`POST /api/reports/{request_id}/share`,
`GET /s/{share_slug}`, `share_url` on `GET /api/reports`) and the
`submissions.share_slug` column — had zero prior test coverage; `GET /r/{id}`
and `GET /api/reports` themselves predate this PR (#17) and are exercised here
only where PR #128 changed their public contract (the new `share_url` field).

The privacy shape asserted below (404, never 403, on an ownership mismatch;
a public share route that takes no auth dependency at all) is taken directly
from the diff's public interfaces — the route signatures and the code's own
stated invariant, mirrored by the existing `get_report_permalink` /
`test_feedback_endpoint.py` 404-not-403 pattern — not from the PR description.

Mocked at the repo-function boundary (`get_pool`, `get_submission_owner`,
`get_or_create_share_slug`, `get_request_id_for_share_slug`, `list_user_reports`,
`fetch_report_html`) — same convention as `test_feedback_endpoint.py`, no real
Postgres pool available to this suite.
"""
from __future__ import annotations

import inspect
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import reports as reports_mod
from app.api.reports import (
    ReportSummary,
    ShareLink,
    create_report_share_link,
    get_report_history,
    get_report_permalink,
    get_shared_report,
)
from app.auth import AuthenticatedUser


def _user(user_id=None) -> AuthenticatedUser:
    return AuthenticatedUser(user_id=user_id or uuid4(), email="user@example.com")


# ── GET /r/{request_id}: ownership privacy (404, never 403) ─────────────────

@pytest.mark.asyncio
async def test_permalink_404s_not_403_when_caller_does_not_own_report():
    other_owner = uuid4()
    caller = _user()
    assert other_owner != caller.user_id

    with patch.object(reports_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(reports_mod, "get_submission_owner", AsyncMock(return_value=other_owner)), \
         patch.object(reports_mod, "fetch_report_html", AsyncMock()) as fetch_mock:
        with pytest.raises(HTTPException) as exc_info:
            await get_report_permalink(uuid4(), caller)

    assert exc_info.value.status_code == 404
    fetch_mock.assert_not_called()


@pytest.mark.asyncio
async def test_permalink_404s_when_report_html_not_yet_stored():
    owner = uuid4()
    with patch.object(reports_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(reports_mod, "get_submission_owner", AsyncMock(return_value=owner)), \
         patch.object(reports_mod, "fetch_report_html", AsyncMock(return_value=None)):
        with pytest.raises(HTTPException) as exc_info:
            await get_report_permalink(uuid4(), _user(owner))

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_permalink_returns_stored_html_for_owner():
    owner = uuid4()
    with patch.object(reports_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(reports_mod, "get_submission_owner", AsyncMock(return_value=owner)), \
         patch.object(reports_mod, "fetch_report_html", AsyncMock(return_value="<html>report</html>")):
        response = await get_report_permalink(uuid4(), _user(owner))

    assert response.status_code == 200
    assert response.body == b"<html>report</html>"


# ── POST /api/reports/{request_id}/share: owner-gated, idempotent mint ──────

@pytest.mark.asyncio
async def test_share_link_404s_when_caller_does_not_own_report():
    """PRD 10's stated privacy stance for report routes: a caller who isn't the
    owner gets the same 404 as a nonexistent report, never a 403 confirming
    someone else's report exists at this request_id."""
    with patch.object(reports_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(reports_mod, "get_or_create_share_slug", AsyncMock(return_value=None)):
        with pytest.raises(HTTPException) as exc_info:
            await create_report_share_link(uuid4(), _user())

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_share_link_response_shape_is_slash_s_slug():
    with patch.object(reports_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(reports_mod, "get_or_create_share_slug", AsyncMock(return_value="abc123")):
        response = await create_report_share_link(uuid4(), _user())

    assert isinstance(response, ShareLink)
    assert response.share_url == "/s/abc123"


@pytest.mark.asyncio
async def test_share_link_is_idempotent_across_repeated_calls():
    """Minting is meant to be idempotent: the same report always yields the same
    slug on a second call, per the endpoint's own docstring contract."""
    request_id = uuid4()
    caller = _user()
    with patch.object(reports_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(reports_mod, "get_or_create_share_slug", AsyncMock(return_value="stable-slug")):
        first = await create_report_share_link(request_id, caller)
        second = await create_report_share_link(request_id, caller)

    assert first.share_url == second.share_url == "/s/stable-slug"


# ── GET /s/{share_slug}: public, unauthenticated, noindex ───────────────────

def test_shared_report_route_takes_no_auth_dependency():
    """The whole point of a share link is that it needs no session — a future
    edit that bolts `Depends(require_user)` onto this route would silently
    break every previously-shared link. Guard the signature directly."""
    params = inspect.signature(get_shared_report).parameters
    assert list(params) == ["share_slug"]


@pytest.mark.asyncio
async def test_shared_report_404s_for_unknown_slug_without_touching_storage():
    with patch.object(reports_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(reports_mod, "get_request_id_for_share_slug", AsyncMock(return_value=None)), \
         patch.object(reports_mod, "fetch_report_html", AsyncMock()) as fetch_mock:
        with pytest.raises(HTTPException) as exc_info:
            await get_shared_report("bogus-slug")

    assert exc_info.value.status_code == 404
    fetch_mock.assert_not_called()


@pytest.mark.asyncio
async def test_shared_report_404s_when_resolved_report_has_no_stored_html():
    with patch.object(reports_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(reports_mod, "get_request_id_for_share_slug", AsyncMock(return_value=uuid4())), \
         patch.object(reports_mod, "fetch_report_html", AsyncMock(return_value=None)):
        with pytest.raises(HTTPException) as exc_info:
            await get_shared_report("some-slug")

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_shared_report_sets_noindex_header_so_it_is_not_crawled():
    with patch.object(reports_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(reports_mod, "get_request_id_for_share_slug", AsyncMock(return_value=uuid4())), \
         patch.object(reports_mod, "fetch_report_html", AsyncMock(return_value="<html>shared</html>")):
        response = await get_shared_report("some-slug")

    assert response.status_code == 200
    assert response.body == b"<html>shared</html>"
    assert response.headers["x-robots-tag"] == "noindex"


# ── GET /api/reports: share_url reflects per-report share state ─────────────

def _history_row(request_id, share_slug):
    return {
        "request_id": request_id,
        "submitted_at": datetime.now(timezone.utc),
        "verdict": "good_to_go",
        "finding_count": 3,
        "highest_severity": "standard",
        "share_slug": share_slug,
    }


@pytest.mark.asyncio
async def test_report_history_share_url_is_none_for_unshared_report():
    request_id = uuid4()
    with patch.object(reports_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(reports_mod, "list_user_reports", AsyncMock(return_value=[_history_row(request_id, None)])):
        rows = await get_report_history(_user())

    assert len(rows) == 1
    assert isinstance(rows[0], ReportSummary)
    assert rows[0].share_url is None
    assert rows[0].permalink == f"/r/{request_id}"


@pytest.mark.asyncio
async def test_report_history_share_url_reflects_existing_slug():
    request_id = uuid4()
    with patch.object(reports_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(reports_mod, "list_user_reports", AsyncMock(return_value=[_history_row(request_id, "xyz789")])):
        rows = await get_report_history(_user())

    assert rows[0].share_url == "/s/xyz789"
    assert rows[0].permalink == f"/r/{request_id}"
