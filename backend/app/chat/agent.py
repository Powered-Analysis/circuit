"""
Chat agent — Phase 1 stub. Replace with real Anthropic call in Phase 2 (PRD 4b).

Phase 3 follow-up handler: answers questions about the critique report.
Session context = context_log output + 7 reviewer reasoning summaries.
Never sees raw input; never re-invokes reviewers.
"""
from __future__ import annotations

import asyncio
import json
import uuid

from app.dispatcher.session_store import SessionState


async def process_message(state: SessionState, user_content: str) -> None:
    """
    Reads user_content, generates a stub response, streams delta events
    into state.response_queue, then enqueues a message_complete event.
    """
    chat_log_id = str(uuid.uuid4())
    turn_index = state.turn_index
    state.turn_index += 1

    state.chat_history.append({"role": "user", "content": user_content, "turn_index": turn_index})

    # Stub: echo a canned response referencing the report verdict
    verdict = state.report.verdict.value
    stub_reply = (
        f"[STUB] Based on the review (verdict: {verdict}), here is what I can tell you: "
        f"the analysis contained {state.report.finding_count} finding(s). "
        f"In Phase 2, this will be replaced with a real Anthropic response grounded "
        f"in the reviewer reasoning summaries and the critique report."
    )

    # Stream word by word to exercise the delta path
    words = stub_reply.split()
    for i, word in enumerate(words):
        chunk = word + (" " if i < len(words) - 1 else "")
        await state.response_queue.put(
            f"event: delta\ndata: {json.dumps({'text': chunk})}\n\n"
        )
        await asyncio.sleep(0.02)

    state.chat_history.append({"role": "assistant", "content": stub_reply, "turn_index": state.turn_index})
    state.turn_index += 1

    await state.response_queue.put(
        f"event: message_complete\ndata: {json.dumps({'chat_log_id': chat_log_id, 'turn_index': turn_index, 'finish_reason': 'stop', 'cache_read_tokens': 0, 'cache_write_tokens': 0})}\n\n"
    )
