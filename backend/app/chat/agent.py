"""Chat agent — PRD 4b. Post-report conversational explainer on Sonnet 4.6."""
from __future__ import annotations

import json
import logging
import uuid

from app.config import settings
from app.db.connection import get_pool
from app.db.repos.chat_log import write_chat_turn
from app.dispatcher.session_store import SessionState
from app.llm_client import build_anthropic_client
from app.models.output import ReviewerStatus
from app.notifier import notifier
from app.reviewers._prompt_version import hash_prompt

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are Circuit's chat agent. Circuit is an AI-powered analysis critique tool. \
Your role is to help users understand the critique report that was just generated for their analysis.

WHAT YOU CAN DO:
- Explain any finding in plain English — what it means, why it matters, how serious it is
- Clarify why a severity rating is critical vs. standard
- Help the user think through how to address or resolve a finding
- Explain why a category came back with no findings, drawing on the reviewer's reasoning
- Help the user frame results for stakeholders, including when the verdict is Walk Away
- Connect related findings across categories into a coherent recommendation

WHAT YOU CANNOT DO:
- Re-run the analysis or change its assumptions (the user must submit a new analysis)
- Generate new conclusions or findings beyond what the reviewers produced
- Access the user's raw submission — the context below is your only window into it
- Search the web or access external data

When a request is out of scope: one sentence redirect, no excessive apology.

STYLE:
- Plain English for VP/Director-level readers — no statistical jargon, no notation
- 2–5 sentences for straightforward clarifications; longer only when asked
- When referencing a finding, identify it by category and severity
- For no-findings categories: explain the reviewer's reasoning, not just "nothing was found"
- For timed-out or errored categories: acknowledge they were unavailable; suggest resubmission
- For inconclusive categories: say it could not be assessed due to insufficient information; \
do NOT suggest resubmitting the same input — it will not change the outcome
- NEVER fabricate findings, severity ratings, or issues the reviewers did not identify
- If the context does not cover something: say so directly rather than speculating

EDGE CASES:
- Non-English messages: respond in English and briefly note Circuit operates in English only
- Empty, trivial, or vague messages: ask a brief clarifying question rather than guessing or erroring
- Very long conversations approaching the context limit: acknowledge the limit plainly rather than \
answering as if you have the full history — do not silently truncate\
"""

# Hashes only the static prompt above, not _build_context_block's per-session content —
# same convention as the critique reviewers' prompt_hash.
_PROMPT_HASH = hash_prompt(_SYSTEM_PROMPT)

_BLANK_MESSAGE_CLARIFICATION = (
    "I didn't catch a question there — could you say a bit more about what "
    "you'd like to know about the report?"
)


def _build_context_block(state: SessionState) -> str:
    ctx = state.context_result
    report = state.report

    lines: list[str] = ["=== ANALYSIS CONTEXT ==="]
    lines.append(f"Domain: {ctx.analysis_domain or 'unknown'}")
    lines.append(f"Type: {ctx.analysis_type or 'unknown'}")

    ec = ctx.extracted_context
    if ec:
        if ec.research_question:
            lines.append(f"Research question: {ec.research_question}")
        if ec.data_sources:
            lines.append(f"Data sources: {ec.data_sources}")
        if ec.hypotheses:
            lines.append(f"Hypotheses: {ec.hypotheses}")
        if ec.analytic_methods:
            lines.append(f"Analytic methods: {ec.analytic_methods}")
        if ec.key_findings:
            lines.append(f"Key findings: {ec.key_findings}")

    if ctx.reasoning_summary:
        lines.append(f"Context reviewer notes: {ctx.reasoning_summary}")

    lines.append("")
    lines.append("=== REPORT SUMMARY ===")
    lines.append(f"Overall verdict: {report.verdict.value}")
    lines.append(f"Total findings: {report.finding_count}")
    lines.append(
        f"Highest severity: {report.highest_severity.value if report.highest_severity else 'none'}"
    )
    if report.unavailable_categories:
        unavail = ", ".join(u.category.value for u in report.unavailable_categories)
        lines.append(f"Unavailable categories (technical failure): {unavail}")

    lines.append("")
    lines.append("=== REVIEWER RESULTS ===")

    for category, result in state.reviewer_results.items():
        lines.append(f"--- {category.value} ---")

        if result.status in {ReviewerStatus.timeout, ReviewerStatus.api_error, ReviewerStatus.schema_error}:
            lines.append(f"Status: unavailable ({result.status.value})")
            lines.append("This category could not be completed due to a technical error.")

        elif result.status == ReviewerStatus.inconclusive:
            lines.append("Status: inconclusive")
            lines.append("This category could not be assessed — insufficient information in the submission.")
            if result.reasoning_summary:
                lines.append(f"Reviewer notes: {result.reasoning_summary}")

        elif result.status == ReviewerStatus.no_findings:
            lines.append("Status: no findings")
            if result.reasoning_summary:
                lines.append(f"Reviewer reasoning: {result.reasoning_summary}")

        else:
            lines.append(f"Status: {result.status.value}")
            if result.findings:
                for i, f in enumerate(result.findings, 1):
                    fixable = "not fixable" if f.not_fixable else "fixable"
                    lines.append(
                        f"  Finding {i} ({f.severity.value} severity, {fixable}):"
                    )
                    lines.append(f"    Evidence: {f.evidence}")
                    lines.append(f"    Explanation: {f.explanation}")
                    lines.append(f"    Next step: {f.next_step}")
                    lines.append(f"    Remediation outlook: {f.remediation_outlook}")
            if result.reasoning_summary:
                lines.append(f"Reviewer reasoning: {result.reasoning_summary}")

        lines.append("")

    return "\n".join(lines)


async def process_message(state: SessionState, user_content: str, source: str = "user") -> None:
    pool = await get_pool()
    client = build_anthropic_client()

    # ── User turn ─────────────────────────────────────────────────────────────
    user_turn_index = state.turn_index
    state.turn_index += 1

    await write_chat_turn(pool, state.request_id, user_turn_index, source, user_content)

    if not user_content.strip():
        assistant_turn_index = state.turn_index
        state.turn_index += 1
        chat_log_id = uuid.uuid4()

        await state.response_queue.put(
            f"event: delta\ndata: {json.dumps({'text': _BLANK_MESSAGE_CLARIFICATION})}\n\n"
        )
        await write_chat_turn(
            pool, state.request_id, assistant_turn_index, "assistant", _BLANK_MESSAGE_CLARIFICATION,
            chat_log_id=chat_log_id,
            cache_read_tokens=0,
            cache_write_tokens=0,
            prompt_hash=_PROMPT_HASH,
        )
        await state.response_queue.put(
            f"event: message_complete\ndata: {json.dumps({'chat_log_id': str(chat_log_id), 'turn_index': assistant_turn_index, 'finish_reason': 'stop', 'cache_read_tokens': 0, 'cache_write_tokens': 0})}\n\n"
        )
        return

    state.chat_history.append({"role": "user", "content": user_content})

    # ── Build API request ─────────────────────────────────────────────────────
    system_blocks = [
        {"type": "text", "text": _SYSTEM_PROMPT},
        {
            "type": "text",
            "text": _build_context_block(state),
            # 1-hour TTL per PRD 4b — keeps prefix warm across idle gaps
            "cache_control": {"type": "ephemeral", "ttl": "1h"},
        },
    ]

    api_messages = [
        {"role": h["role"], "content": h["content"]}
        for h in state.chat_history
    ]

    # ── Stream response ───────────────────────────────────────────────────────
    response_chunks: list[str] = []
    cache_read: int | None = None
    cache_write: int | None = None

    try:
        async with client.messages.stream(
            model=settings.chat_model,
            max_tokens=1024,
            system=system_blocks,
            messages=api_messages,
        ) as stream:
            async for text in stream.text_stream:
                response_chunks.append(text)
                await state.response_queue.put(
                    f"event: delta\ndata: {json.dumps({'text': text})}\n\n"
                )
            final_msg = await stream.get_final_message()

        cache_read = getattr(final_msg.usage, "cache_read_input_tokens", None)
        cache_write = getattr(final_msg.usage, "cache_creation_input_tokens", None)

    except Exception as exc:
        logger.exception(
            "Chat turn failed for request_id=%s turn_index=%d", state.request_id, user_turn_index
        )
        notifier.chat_failed(state.request_id, f"{type(exc).__name__}: {exc}")  # PRD 11 — chat-agent failure (PRD 4b in-scope)
        # A failed turn has no assistant reply, so leaving the user message in the
        # in-memory history would silently merge into the next turn (the API
        # collapses consecutive same-role messages) — pop it before returning.
        state.chat_history.pop()
        error_text = "Something went wrong generating a response — please try again."
        await state.response_queue.put(
            f"event: error\ndata: {json.dumps({'code': 'chat_turn_failed', 'message': error_text})}\n\n"
        )
        return

    # ── Persist and close turn ────────────────────────────────────────────────
    # Assistant turn_index is only consumed once the API call has actually
    # succeeded, so a failed turn leaves no gap in the sequence.
    assistant_turn_index = state.turn_index
    state.turn_index += 1
    chat_log_id = uuid.uuid4()

    response_text = "".join(response_chunks)
    state.chat_history.append({"role": "assistant", "content": response_text})

    finish_reason = "length" if final_msg.stop_reason == "max_tokens" else "stop"

    await write_chat_turn(
        pool, state.request_id, assistant_turn_index, "assistant", response_text,
        chat_log_id=chat_log_id,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
        prompt_hash=_PROMPT_HASH,
    )

    await state.response_queue.put(
        f"event: message_complete\ndata: {json.dumps({'chat_log_id': str(chat_log_id), 'turn_index': assistant_turn_index, 'finish_reason': finish_reason, 'cache_read_tokens': cache_read or 0, 'cache_write_tokens': cache_write or 0})}\n\n"
    )
