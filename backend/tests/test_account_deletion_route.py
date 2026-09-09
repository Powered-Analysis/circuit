"""
DELETE /api/account/data — self-service "delete my data" (PRD 10 §127-129,
PRD 9 §292) — falsifying tests written from spec, independent of the
implementation.

Governing spec:
  - PRD 10 (refs/circuit-prds/v1/prd10_web_application_ui.md), § User Settings
    dashboard, line 129: "'Delete my data' control (PRD 9, Q9-2) with
    confirmation — triggers full account/data deletion (Q9-1). This is the
    only data-removal option in v1."
  - PRD 9 (refs/circuit-prds/v1/prd9_data_logging_privacy.md), line 292,
    "Data deletion (Q9-1 / Q9-2)": deletion scope is "everything except my
    email"; "The mechanism is a server-side `delete_user_data(user_id)`
    function." PRD 9's own line 292 still describes v1 as an
    operator-run-manually-after-an-alert flow — superseded for this route by
    Nicky's ratified decision below, per the operating agreement's "living
    documents" rule (canonical decisions supersede stale PRD text in place,
    they don't coexist with it).

Governing issue: #23 ("C13: Frontend 4 - chat, history, account settings")
and #118 ("Backend endpoint for the 'Delete my data' settings control —
blocks C13 account-settings slice"), both closed by PR #133. #118's
blocking question was which v1 delivery mechanism to build; Nicky's ratifying
comment is unambiguous and explicitly overrides the PRD/docstring text:
"The user **must** be able to self-delete their data in v1, even if this
requires building the API routes. Treat my decision as canonical and
superseding any docstrings or PRDs." That decision is the acceptance
criterion this file falsifies: a caller can self-serve their own deletion,
and only their own.

Public interfaces exercised (from the diff, not the PR description):
`app.api.account.delete_my_data(user: AuthenticatedUser = Depends(require_user))
-> Response`, which calls `app.data_deletion.delete_user_data(pool, user_id)`.
`delete_user_data` itself (scope, cascade, storage-failure isolation) is
already covered independently in test_data_deletion.py; this file is scoped
to the HTTP-layer contract only, per the SDET backlog note on issue #137.

Mocked at the repo-function boundary (`get_pool`, `delete_user_data`) — no
real Postgres pool available to this suite, same convention as
test_feedback_endpoint.py.
"""
from __future__ import annotations

import inspect
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.params import Depends

from app.api import account as account_mod
from app.api.account import delete_my_data
from app.auth import AuthenticatedUser, require_user
from app.data_deletion import DeletionResult


def _user(user_id) -> AuthenticatedUser:
    return AuthenticatedUser(user_id=user_id, email="user@example.com")


def _empty_result() -> DeletionResult:
    return DeletionResult(
        submissions_deleted=0, attachments_deleted=0, reports_deleted=0, storage_failures=0
    )


# ── Auth wiring (structural regression guard) ────────────────────────────────

def test_delete_my_data_route_requires_auth_dependency():
    """A future edit that drops `Depends(require_user)` from this route would
    let anyone delete anyone's data with no session at all — guard the
    signature directly, mirroring test_report_recovery_sharing.py's inverse
    check on the public share route."""
    params = inspect.signature(delete_my_data).parameters
    assert list(params) == ["user"]
    default = params["user"].default
    assert isinstance(default, Depends)
    assert default.dependency is require_user


# ── Ownership: the target user_id always comes from the verified token ──────

@pytest.mark.asyncio
async def test_delete_my_data_scopes_deletion_to_the_authenticated_caller():
    """Nicky's ratified decision on #118: the user self-deletes their *own*
    data. The route takes no request body and no path/query user id — the
    only input is the `require_user`-verified caller — so the deleted user_id
    must always equal the caller's, never a different one."""
    caller_id = uuid4()
    pool = object()

    with patch.object(account_mod, "get_pool", AsyncMock(return_value=pool)), \
         patch.object(account_mod, "delete_user_data", AsyncMock(return_value=_empty_result())) as delete_mock:
        await delete_my_data(_user(caller_id))

    delete_mock.assert_awaited_once_with(pool, caller_id)


@pytest.mark.asyncio
async def test_delete_my_data_never_leaks_across_two_different_callers():
    """Two distinct callers in sequence must each only ever delete their own
    data — falsifies any accidental sharing of module-level state between
    requests."""
    first_caller, second_caller = uuid4(), uuid4()
    assert first_caller != second_caller
    pool = object()

    with patch.object(account_mod, "get_pool", AsyncMock(return_value=pool)), \
         patch.object(account_mod, "delete_user_data", AsyncMock(return_value=_empty_result())) as delete_mock:
        await delete_my_data(_user(first_caller))
        await delete_my_data(_user(second_caller))

    assert [call.args[1] for call in delete_mock.await_args_list] == [first_caller, second_caller]


# ── Success contract ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_delete_my_data_returns_204_with_empty_body_on_success():
    """PRD 10's control triggers deletion on confirmation; nothing in PRD 9/10
    asks the client to render `DeletionResult`'s counts, and the route's own
    contract is `status_code=204`. A 204 must carry no body."""
    with patch.object(account_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(account_mod, "delete_user_data", AsyncMock(return_value=_empty_result())):
        response = await delete_my_data(_user(uuid4()))

    assert response.status_code == 204
    assert response.body in (b"", None)


@pytest.mark.asyncio
async def test_delete_my_data_calls_delete_user_data_exactly_once():
    with patch.object(account_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(account_mod, "delete_user_data", AsyncMock(return_value=_empty_result())) as delete_mock:
        await delete_my_data(_user(uuid4()))

    delete_mock.assert_awaited_once()
