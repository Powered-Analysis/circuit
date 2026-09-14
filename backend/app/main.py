"""FastAPI application entry point."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import fly_oidc, retention
from app.api.account import router as account_router
from app.api.feedback import router as feedback_router
from app.api.rate_limit import router as rate_limit_router
from app.api.reports import router as reports_router
from app.api.submissions import router as submissions_router
from app.api.sessions import router as sessions_router
from app.config import settings
from app.db.connection import close_pool, get_pool
from app.llm_client import check_auth_config
from app.log_redaction import install_access_log_redaction


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Route app.* records (e.g. fly_oidc's WIF/OIDC status lines) through a
    # real root handler and lift the app logger to INFO so those lines stop
    # hitting Python's last-resort handler. Root stays at WARNING, so
    # third-party libraries (httpx, asyncpg, …) don't start logging at INFO,
    # and uvicorn's own loggers (propagate=False) aren't double-logged.
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("app").setLevel(logging.INFO)
    # Fail fast on a partial WIF config rather than booting into a mode that
    # silently fails every Anthropic call at runtime (app/llm_client.py).
    check_auth_config()
    # Strip access_token query params out of the access log before any request
    # is served (the chat SSE stream carries the session token there — see
    # app/log_redaction.py).
    install_access_log_redaction()
    # Warm the DB pool on startup
    pool = await get_pool()
    oidc_task = None
    scrub_task = None
    try:
        # Keep the Fly OIDC identity token fresh for Anthropic WIF (no-op off Fly)
        oidc_task = await fly_oidc.start()
        # Daily 90-day retention scrub (PRD 9 §Data Retention) — see app/retention.py
        # for why an in-process loop is v1's scheduled invocation.
        scrub_task = retention.start(pool)
        yield
    finally:
        if oidc_task is not None:
            oidc_task.cancel()
            try:
                await oidc_task
            except asyncio.CancelledError:
                pass
        if scrub_task is not None:
            scrub_task.cancel()
            try:
                await scrub_task
            except asyncio.CancelledError:
                pass
        await close_pool()


app = FastAPI(title="Circuit", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(submissions_router)
app.include_router(sessions_router)
app.include_router(rate_limit_router)
app.include_router(reports_router)
app.include_router(feedback_router)
app.include_router(account_router)


@app.get("/health")
async def health():
    return {"status": "ok"}


# Serve the built SPA (see frontend/README.md), if present. Mounted last so
# API routers above keep precedence over "/". No dist dir (e.g. a bare
# pytest run, or local dev without a frontend build) simply skips this.
_frontend_dist = (
    Path(settings.frontend_dist_dir)
    if settings.frontend_dist_dir
    else Path(__file__).resolve().parents[2] / "frontend" / "dist"
)
if _frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=_frontend_dist, html=True), name="spa")
