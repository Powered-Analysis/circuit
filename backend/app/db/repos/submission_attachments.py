from __future__ import annotations

from uuid import UUID, uuid4

import asyncpg


async def record_attachment(
    pool: asyncpg.Pool,
    request_id: UUID,
    attachment_type: str,
    storage_url: str | None,
    original_filename: str,
    mime_type: str,
    size_bytes: int,
    position: int,
    validation_status: str,
) -> UUID:
    row_id = uuid4()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO submission_attachments (
                id, request_id, attachment_type, storage_url,
                original_filename, mime_type, size_bytes, position, validation_status
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            """,
            row_id,
            request_id,
            attachment_type,
            storage_url,
            original_filename,
            mime_type,
            size_bytes,
            position,
            validation_status,
        )
    return row_id
