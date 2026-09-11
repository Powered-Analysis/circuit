"""
Startup INFO-level logging for `app.*` loggers — falsifying test derived
from issue #82's acceptance criteria, independent of the implementation
that shipped in PR #183.

Governing spec — issue #82 ("C37: Staging deploy hardening — schema
provisioning step, single-Machine pin, WIF INFO observability (from #66)")
scope item 2 and acceptance criteria:
  - Scope: "WIF/app INFO logs surfaced (`backend/app/main.py`): configure a
    root log handler at INFO on startup ... so `app.*` INFO records (the
    Fly-OIDC mint/WIF-not-configured lines) stop being dropped by Python's
    last-resort handler. Uvicorn's own loggers have `propagate=False`, so no
    double-logging."
  - Acceptance criterion: "A fresh `./run.sh` (or staging boot) emits the
    WIF status INFO lines to stdout/Fly logs; WARNING+ behavior unchanged."

The WIF status lines are logged through `app.fly_oidc`'s module logger (a
child of `app`, per Python logging's dotted-name hierarchy) — see
`app/fly_oidc.py::start`, which logs "Anthropic WIF not configured..." at
INFO when WIF isn't active (the common case off Fly / in local dev). Before
a startup routes `app.*` through a configured handler at INFO, that logger's
effective level inherits root's WARNING default, so the record never clears
the level check at all.

Per the SDET independence rule, this test is derived from the issue only,
never from PR #183's description or rationale. It exercises the real
`app.main.lifespan` context manager (the public startup hook FastAPI
invokes), mocking only the DB pool at the `get_pool`/`close_pool` boundary
(the convention already used in test_account_deletion_route.py and
test_report_recovery_sharing.py) — `fly_oidc.start()` runs for real since,
absent WIF credentials in the test environment, it is itself a documented
no-op that only logs and returns `None` (no network or filesystem I/O).
"""
from __future__ import annotations

import logging
from unittest.mock import AsyncMock, patch

import pytest

from app import main as main_mod


@pytest.fixture
def restore_logging_state():
    app_logger = logging.getLogger("app")
    probe_logger = logging.getLogger("some_third_party_lib")
    saved_app_level = app_logger.level
    saved_probe_level = probe_logger.level
    try:
        yield
    finally:
        app_logger.setLevel(saved_app_level)
        probe_logger.setLevel(saved_probe_level)


@pytest.mark.asyncio
async def test_lifespan_startup_enables_info_for_app_logger_only(restore_logging_state):
    """Issue #82 AC: WIF status INFO lines must be emitted after a fresh
    startup, while WARNING+ behavior for everything else is unchanged. The
    `app` logger gaining INFO is what lets `app.fly_oidc`'s WIF status line
    through; an unrelated (third-party-style) logger must stay at its
    pre-startup WARNING+-only threshold — the fix must not blanket-enable
    INFO logging process-wide."""
    probe_logger = logging.getLogger("some_third_party_lib")
    assert not probe_logger.isEnabledFor(logging.INFO), (
        "test precondition: the probe logger must start below INFO so the "
        "assertion after startup is meaningful"
    )

    with patch.object(main_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(main_mod, "close_pool", AsyncMock()):
        async with main_mod.lifespan(main_mod.app):
            assert logging.getLogger("app").isEnabledFor(logging.INFO)
            assert logging.getLogger("app.fly_oidc").isEnabledFor(logging.INFO)
            assert not probe_logger.isEnabledFor(logging.INFO)
            assert probe_logger.isEnabledFor(logging.WARNING)


@pytest.mark.asyncio
async def test_fly_oidc_wif_not_configured_line_is_logged_at_info(restore_logging_state, caplog):
    """Issue #82 scope: the concrete line this fix exists to surface is
    `app.fly_oidc`'s "WIF not configured" status line — the common case off
    Fly / with a static API key, which is how this test environment runs.
    Confirms the record itself is an INFO-level record from the `app.*`
    hierarchy, not merely that some handler exists."""
    with patch.object(main_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(main_mod, "close_pool", AsyncMock()), \
         caplog.at_level(logging.INFO, logger="app.fly_oidc"):
        async with main_mod.lifespan(main_mod.app):
            pass

    info_records = [r for r in caplog.records if r.name == "app.fly_oidc"]
    assert any(r.levelno == logging.INFO for r in info_records)
