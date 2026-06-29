"""FastAPI application entry point."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.submissions import router as submissions_router
from app.api.sessions import router as sessions_router
from app.db.connection import close_pool, get_pool


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm the DB pool on startup
    await get_pool()
    yield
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


@app.get("/health")
async def health():
    return {"status": "ok"}
