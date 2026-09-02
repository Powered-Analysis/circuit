"""Server-side Supabase Storage uploads for submission attachments (PRD 9a).

The backend uploads directly with SUPABASE_SECRET_KEY (Fly container -> Supabase
Storage) rather than issuing a browser-facing signed URL — see
technical_architecture_spec.md's component diagram.
"""
from __future__ import annotations

import logging
import re
from uuid import UUID

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_filename(filename: str) -> str:
    cleaned = _UNSAFE_FILENAME_CHARS.sub("_", filename).strip("_")
    return cleaned or "file"


async def upload_attachment(
    request_id: UUID,
    position: int,
    filename: str,
    content: bytes,
    mime_type: str,
) -> str | None:
    """Uploads one attachment to Supabase Storage, returning the in-bucket key.

    Returns None (never raises) on any failure — the review already runs off the
    in-memory bytes the dispatcher holds, so a failed durable copy must not fail
    the review. A NULL storage_url is itself a valid, representable state (it's
    also what the 12-month retention scrub produces).
    """
    if not settings.supabase_url or not settings.supabase_secret_key:
        return None

    key = f"{request_id}/{position}_{_safe_filename(filename)}"
    url = f"{settings.supabase_url}/storage/v1/object/{settings.supabase_storage_bucket}/{key}"

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                url,
                content=content,
                headers={
                    # Supabase's API gateway requires `apikey` on every request
                    # independent of the bearer token (see app/auth.py); for a
                    # privileged Storage write both carry the secret key.
                    "apikey": settings.supabase_secret_key,
                    "Authorization": f"Bearer {settings.supabase_secret_key}",
                    "Content-Type": mime_type,
                    "x-upsert": "true",
                },
            )
    except httpx.HTTPError as exc:
        logger.warning(
            "Supabase Storage upload unreachable (request_id=%s, position=%d): %s",
            request_id, position, exc,
        )
        return None

    if resp.status_code not in (200, 201):
        logger.warning(
            "Supabase Storage upload failed (request_id=%s, position=%d): HTTP %d",
            request_id, position, resp.status_code,
        )
        return None

    return key
