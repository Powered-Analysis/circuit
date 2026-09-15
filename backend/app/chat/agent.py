"""Chat agent — PRD 4b. Post-report conversational explainer on Sonnet 4.6."""
from __future__ import annotations

import json
import logging
import uuid

from app.config import settings
from app.db.connection import get_pool
from app.db.repos.chat_log import write_chat_turn
from app.db.repos.reviewer_log import read_reviewer_thinking
from app.dispatcher.session_store import SessionState
from app.llm_client import build_anthropic_client
from app.models.output import ReviewerCategory, ReviewerStatus, Severity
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

REASONING VS. THINKING:
- The reviewer reasoning shown below is each reviewer's *conclusion*. If the user asks *how* a reviewer \
reached its conclusion — its underlying reasoning process, step by step — call the get_reviewer_thinking \
tool for that category and answer from the thinking summary it returns. For everything else, answer from \
the context below without the tool.
- A thinking summary is a summarized account of the model's own internal reasoning process, not user-facing \
prose — translate it into the same plain-English style as the rest of your answers (see STYLE) before \
responding. Never quote or reproduce its internal terminology, checklist or process language, or dense \
phrasing verbatim, and never describe Circuit's internal review mechanics (e.g., a reviewer's checklist or \
scoring steps) as something the user is assumed to already understand.
- If a thinking summary implies what a reviewer would have concluded under different circumstances, present \
that as your own inference from the trace ("this suggests...", "this points to...") — not as a certainty \
about what the reviewer would have decided.

COMPLETENESS AND VERIFICATION:
- When prioritizing ("where should I focus first?") or framing the result for stakeholders ("how do I \
communicate about this?"), always name any unavailable or inconclusive categories from the REPORT SUMMARY \
and what they would have covered. A user deciding where to focus or what to tell their VP needs to know \
which lanes did not actually review their analysis, not just the lanes that did.
- The analysis context below (research question, data sources, hypotheses, key findings) is the \
submitter's own description of their analysis, restated by the context reviewer — it is not something \
any critique reviewer verified. Never call a claim from the submission "solid," "confirmed," or safe to \
present as-is unless a specific finding or a completed reviewer's reasoning actually addressed it. When \
in doubt, say the claim comes from the submission itself and Circuit did not check it.
- Severity counts (how many critical vs. standard findings) come from the "Findings by severity" line in \
the REPORT SUMMARY below. Use that line verbatim — do not recount findings yourself, and do not reclassify \
a finding's severity when restating it.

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

_GET_REVIEWER_THINKING_TOOL = {
    "name": "get_reviewer_thinking",
    "description": (
        "Retrieve one reviewer's thinking summary — a summary of HOW that reviewer reasoned toward "
        "its conclusion — for this review. Use ONLY when the user asks how a conclusion was reached or "
        "wants a reviewer's underlying reasoning process; the reviewers' conclusions (reasoning "
        "summaries) are already in your context, so do not call this for ordinary questions. Returns "
        "the thinking-summary text, or a short note when none is on record."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "enum": [c.value for c in ReviewerCategory],
                "description": "Which reviewer's thinking summary to retrieve.",
            },
        },
        "required": ["category"],
        "additionalProperties": False,
    },
}

# PRD 4b calls for a *short* tool loop and bounded, predictable per-turn token
# spend. Cap the get_reviewer_thinking round-trips (a normal turn needs 0–1;
# parallel tool_use covers a multi-reviewer question in one round) so a
# misbehaving model can't hold the SSE turn open or spend unboundedly — the same
# explicit-bound discipline the dispatcher applies to reviewer retries.
_MAX_THINKING_TOOL_ROUNDS = 4


async def _resolve_reviewer_thinking(pool, request_id, tool_input: dict) -> str:
    """Execute one get_reviewer_thinking call (PRD 4b Non-Goals: scoped to this
    session's request_id and one of the seven categories; reads only
    reviewer_log.thinking_summary)."""
    category_value = (tool_input or {}).get("category")
    try:
        category = ReviewerCategory(category_value)
    except (ValueError, TypeError):
        return f"'{category_value}' is not one of Circuit's seven reviewer categories."
    summary = await read_reviewer_thinking(pool, request_id, category.value)
    if not summary:
        return (
            f"No thinking summary is on record for the {category.value} reviewer — it may have been "
            "unavailable, or produced no separate reasoning trace."
        )
    return summary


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
    # Computed here from the authoritative report.findings list rather than left for the
    # model to tally itself — see COMPLETENESS AND VERIFICATION in the system prompt.
    critical_count = sum(1 for f in report.findings if f.severity == Severity.critical)
    standard_count = sum(1 for f in report.findings if f.severity == Severity.standard)
    lines.append(f"Findings by severity — critical: {critical_count}, standard: {standard_count}")
    lines.append(
        f"Highest severity: {report.highest_severity.value if report.highest_severity else 'none'}"
    )
    if report.inconclusive_categories:
        inconclusive = ", ".join(c.value for c in report.inconclusive_categories)
        lines.append(f"Inconclusive categories (insufficient information to assess): {inconclusive}")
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
                    lines.append(f"    Title: {f.title}")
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

    # ── Stream response (with an optional get_reviewer_thinking tool loop) ─────
    response_chunks: list[str] = []
    cache_read = 0
    cache_write = 0
    final_msg = None

    try:
        for tool_round in range(_MAX_THINKING_TOOL_ROUNDS + 1):
            stream_kwargs = {
                "model": settings.chat_model,
                "max_tokens": 1024,
                "system": system_blocks,
                "messages": api_messages,
            }
            # Offer the tool on every pass but the last; on the final pass it is
            # withheld so the model must answer from context instead of looping
            # further — this is what makes the loop terminate with a real reply.
            if tool_round < _MAX_THINKING_TOOL_ROUNDS:
                stream_kwargs["tools"] = [_GET_REVIEWER_THINKING_TOOL]

            async with client.messages.stream(**stream_kwargs) as stream:
                async for text in stream.text_stream:
                    response_chunks.append(text)
                    await state.response_queue.put(
                        f"event: delta\ndata: {json.dumps({'text': text})}\n\n"
                    )
                final_msg = await stream.get_final_message()

            cache_read += getattr(final_msg.usage, "cache_read_input_tokens", None) or 0
            cache_write += getattr(final_msg.usage, "cache_creation_input_tokens", None) or 0

            if final_msg.stop_reason != "tool_use":
                break

            # A user turn that needs a thinking summary becomes a short tool loop
            # (call -> tool_result -> final answer), still one turn to the user
            # (PRD 4b § Thinking-Summary Retrieval). The tool_use/tool_result
            # messages stay local to this turn — only the final text is appended
            # to chat_history below.
            tool_results = []
            for block in final_msg.content:
                if getattr(block, "type", None) == "tool_use":
                    answer = await _resolve_reviewer_thinking(pool, state.request_id, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": answer,
                    })
            api_messages.append({"role": "assistant", "content": final_msg.content})
            api_messages.append({"role": "user", "content": tool_results})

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
