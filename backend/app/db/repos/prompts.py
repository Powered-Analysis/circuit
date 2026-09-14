from __future__ import annotations

import json

import asyncpg

from app.models.output import PromptProvenance


async def upsert_prompt(pool: asyncpg.Pool, prov: PromptProvenance) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO prompts (
                prompt_hash, reviewer_category, system_prompt_text, user_template_hash,
                user_template_text, model, effort, thinking_display, max_tokens, output_schema
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
            ON CONFLICT (prompt_hash) DO NOTHING
            """,
            prov.prompt_hash,
            prov.reviewer_category,
            prov.system_prompt_text,
            prov.user_template_hash,
            prov.user_template_text,
            prov.model,
            prov.effort,
            prov.thinking_display,
            prov.max_tokens,
            json.dumps(prov.output_schema),
        )
