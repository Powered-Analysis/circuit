"""FastAPI application entry point."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import fly_oidc
from app.api.feedback import router as feedback_router
from app.api.rate_limit import router as rate_limit_router
from app.api.reports import router as reports_router
from app.api.submissions import router as submissions_router
from app.api.sessions import router as sessions_router
from app.db.connection import close_pool, get_pool
from app.log_redaction import install_access_log_redaction


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Strip access_token query params out of the access log before any request
    # is served (the chat SSE stream carries the session token there — see
    # app/log_redaction.py).
    install_access_log_redaction()
    # Warm the DB pool on startup
    await get_pool()
    oidc_task = None
    try:
        # Keep the Fly OIDC identity token fresh for Anthropic WIF (no-op off Fly)
        oidc_task = await fly_oidc.start()
        yield
    finally:
        if oidc_task is not None:
            oidc_task.cancel()
            try:
                await oidc_task
            except asyncio.CancelledError:
                pass
        await close_pool()


app = FastAPI(title="Circuit", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Phase 3: lock to the frontend origin
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(submissions_router)
app.include_router(sessions_router)
app.include_router(rate_limit_router)
app.include_router(reports_router)
app.include_router(feedback_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
