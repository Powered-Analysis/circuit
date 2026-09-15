# Circuit Engineering Notebook

## What this document is

This notebook records the architectural **decisions**, **patterns**, and **choices** made while building Circuit — one level below the PRDs in `refs/circuit-prds/v1/`. The PRDs say *what* the product must do; this notebook says *how the code does it and why it's shaped that way*.

It is written for a reader who is expert in R and comfortable in Python, but not necessarily fluent in the surrounding tooling (FastAPI, pytest, Supabase, Fly.io, React). Jargon gets a one-line definition the first time it appears.

**Conventions:**
- This is a **living document and the ground truth** for how the codebase works — not a log. Every coding segment adds a dated chapter for its own work, **and updates any earlier section whose decision it changes**, so that reading the notebook always describes the code as it currently is.
- **Revising a prior decision demands extra caution.** Before editing an earlier section: re-read the original rationale and the governing PRD, confirm the old decision is genuinely superseded (not just inconvenient), and make the change deliberately — note in the revised section what changed, when, and why (e.g., "*Revised 2026-08-01: … because …*"). If you're not certain the old decision is wrong, flag the tension in your own chapter instead of rewriting.
- Each chapter covers: the decisions made (with alternatives and why), the patterns introduced (anchored to real file paths), choices deferred or constrained, and a 5-minute orientation for modifying that chapter's code.
- Existing patterns documented here are **precedent, not suggestions**. An agent (or human) departing from them must say so, explain why, and update the affected sections per the rule above.
- Chapters link to the PRD(s) they implement.

---

# Chapter 0 — The engine as built (backfill) · 2026-07-05

*Reconstructed from the git history and the code itself; the engine was built by the CPO between late June and early July 2026, before this notebook existed. Implements PRDs 2 (backend half), 3, 4, 4a, 4b, 5, 6, and the PRD 9 schema.*

## 0.1 How the engine came to be (the commit story)

The git history shows a deliberate build order, and it's worth internalizing because it *is* the project's development philosophy:

1. **`413d2bf` — the whole skeleton first, with fake reviewers.** The very first backend commit created *every* module — dispatcher, aggregator, session store, both API streams, all DB repos, the schema, and all seven reviewer files — but the reviewers were stubs (`app/reviewers/_stub_base.py`) that sleep 0.3–2 s and return canned findings. This meant the full three-phase pipeline, SSE streaming, and persistence could be exercised end-to-end **without a single LLM call** before any prompt was written.
2. **Real reviewers swapped in one at a time**, each on its own branch/PR: context reviewer (`c8bb0a9`), Measurement + the shared base class (`2557ad3`), Selection Bias (`363723e`), the chat agent (`fbc07bb`), then the remaining five critique reviewers in one commit (`ca212cd`) once the pattern was proven.
3. **Observability last** (`88ac9a6`, `481f233`): `prompt_hash` and `app_version` stamping were added across the board after the behavior settled.

Two small fix commits are instructive:
- **`a116f7a`** raised the per-reviewer timeout from 60 s to 120 s — real Opus calls with high reasoning effort were hitting the 60 s ceiling. Lesson: timeout values in `app/config.py` are empirical, not principled; expect to tune them.
- **`401da2b`** dropped `"ttl": 3600` from the chat agent's cache control because the API rejected an integer seconds value. The chat context cache now sets the 1-hour TTL PRD 4b specifies via the string enum the API actually accepts, `"ttl": "1h"`.

**The takeaway pattern — stubs before prompts:** every risky integration was validated with a fake implementation behind the real interface before spending tokens. Later segments should copy this move (it's also why the test suite in Segment 1 can run offline).

## 0.2 The three-phase dispatcher (PRD 4)

`app/dispatcher/dispatcher.py::dispatch()` is the heart of the backend. It is an **async generator** — a Python function using `yield` inside `async def`, producing values one at a time as they become ready. Each yielded value is a pre-formatted SSE string (see §0.7), and FastAPI streams each one to the browser the moment it's yielded. This is why the UI can show live progress: the function literally pauses at each `yield` and resumes when the next reviewer finishes.

The phases, in order:
1. **Gate 1** — `_gate1_validate()`: cheap, deterministic structural checks (text ≤ 50k chars, ≤ 5 files, ≤ 10 MB each, accepted MIME types). Limits live as constants in `app/models/input.py` (PRD 2). No LLM involved; rejects cost nothing.
2. **Phase 1 — context reviewer** (PRD 4a): a single LLM call that both gates ("is this a reviewable quantitative analysis?") and extracts structured context (domain, type, research question, methods…). If it rejects, the user gets a plain-English `context_rejected` event and the seven critique reviewers never run — this is the cost firewall.
3. **Phase 2 — parallel fan-out**: all seven critique reviewers are started simultaneously as `asyncio.create_task(...)` tasks and consumed with `asyncio.as_completed(...)`, which yields results *in completion order*, not launch order. (R analogy: like `future_lapply` with a callback per finished worker rather than waiting for all.) Each result is persisted to `reviewer_log` immediately upon completion — a crash mid-review loses in-flight reviewers but not finished ones.
4. **Phase 3 — aggregation + chat handoff**: `app/dispatcher/aggregator.py::assemble_report()` collects findings, derives the verdict, finalizes `critique_log`, stashes a `SessionState` in the in-memory session store, and yields the terminal `report` event.

**Decision — the extraction is done once and passed in-memory.** The context reviewer parses attachments (e.g., PDF) once; the seven critique reviewers receive `CritiqueReviewerInput` built from that in-memory result, never re-reading the raw files. Rationale (from the Tech Spec): eight independent extractions would not be deterministic, and it would multiply cost. Only the Data Visualization reviewer additionally receives the raw figure bytes.

## 0.3 Retry and timeout semantics (PRD 4) — the rule that must not be broken

`_run_reviewer_with_timeout()` in `dispatcher.py` implements a precise policy:
- `api_error` and `schema_error` get **exactly one immediate retry** (`_RETRYABLE_STATUSES`).
- **Timeout is retried once too** (PRD 4), but **at reduced effort**: a first-attempt timeout falls through to a single retry made with `reviewer.review(inp, effort=settings.reviewer_fallback_effort)` (default `low`), while `api_error`/`schema_error` retries repeat the call at the normal effort. Rationale: on the 2026-09-14 staging smoke test every timed-out lane also timed out on its identical retry (successful high-effort calls ran p50 73 s / p90 103 s / p99 118 s against the 120 s limit), so the identical retry only doubled the tail; a cheaper pass returns a thinner lane instead of an unavailable one. A fallback success is stamped `<model>-fallback-<effort>` on `reviewer_backend`. Worst case is still 2× `reviewer_timeout_seconds` for a category, acceptable because reviewers run in parallel — the review's critical path is the slowest category, not the sum.
- A reviewer that fails both attempts does **not** fail the review; it becomes an `UnavailableCategory` in the report. The review as a whole fails only if *all* reviewers fail (`review_failed` event).
- When a retry succeeds, the first attempt's error is recorded in `error_detail` ("Succeeded on retry. Initial failure: …") so intermittent API trouble is visible in the logs even when users never see it.

The helper `_attempt()` has a deliberate shape: it returns `(result, None)` on success, `(None, error_detail)` on a retriable failure, and **raises** `asyncio.TimeoutError` so the caller can distinguish a timeout from other failures. It retries a timeout like any other failure, but a *terminal* timeout (both attempts) is recorded with `status = timeout` and a `-timeout` backend suffix rather than `api_error`. Keep that asymmetry; it encodes that distinction.

## 0.4 The reviewers are interchangeable parts behind one agreed-upon shape

The single most important structural decision in the engine is that the dispatcher never knows *what a reviewer is* — only *what it promises to do*. That promise is: "give me the submission, and I'll hand back a result object." Every reviewer keeps that promise the same way, so the dispatcher can treat all eight (the context reviewer + seven critique reviewers) as identical black boxes.

**The R parallel.** In R you can write a function that calls `summary(x)` on whatever `x` you pass it, and it works on a data frame, a linear model, or your own custom class — as long as that object knows how to respond to `summary()`. You never declared a shared parent class; the object just has to *behave* the right way. Python has the same idea, and Circuit makes it explicit with a **Protocol**: a written-down description of the one method a reviewer must provide. `app/reviewers/interface.py` defines two of them — `ContextReviewerProtocol` and `CritiqueReviewerProtocol` — and each says, in effect, "a reviewer is anything with a method `review(submission)` that returns a result." No inheritance, no base class required; matching the shape is enough. (The `async def` in that shape just means the method is allowed to pause while it waits on the network — see §0.2 — so many reviewers can be in flight at once.)

Three consequences, all deliberate:
- **Reviewers report failure by returning, not by crashing.** A reviewer never throws an error for an *expected* problem (a timeout, a bad API response). Instead it returns a normal `ReviewerResult` whose `status` field says what happened: `success`, `no_findings`, `inconclusive`, `timeout`, `api_error`, or `schema_error`. The dispatcher then only has to read one field to know the outcome, rather than catching a zoo of different error types. A thrown exception means a genuine bug, not a reviewer that had nothing to say. (This is the R equivalent of a function that always returns a status object instead of calling `stop()` — the caller inspects `$status` rather than wrapping everything in `tryCatch`.)
- **Fake reviewers slot in for free.** The stub reviewers in `_stub_base.py` keep the same promise, so the entire pipeline runs with no API calls and no cost (this is what makes the offline test suite in Segment 1 possible).
- **A future reviewer is a one-file swap.** The planned v2 upgrade — giving a computation reviewer a real R sandbox to run code against the dataset — changes only that one reviewer file. The dispatcher, aggregation, streaming, and logging never notice, because they only ever saw the promise, not the implementation.

`app/reviewers/__init__.py::build_reviewer_registry()` is the one place the concrete reviewers are named: it returns a lookup table mapping each `ReviewerCategory` to a reviewer instance. To add or replace a reviewer, you edit this table and nothing else.

## 0.5 The reviewer pattern: a base class plus a prompt (PRDs 5–6)

Each of the seven critique reviewer files (e.g., `app/reviewers/measurement.py`) is essentially **two class attributes**: a `category` and a `system_prompt` string. All mechanics — the Anthropic API call, JSON-schema-constrained output, response parsing, error typing, latency/token accounting — live once in `app/reviewers/_critique_base.py::BaseCritiqueReviewer`. Therefore: **changing a reviewer's behavior means editing its prompt, not writing code.** This is the single most important convention for future work.

Two shared prompt footers are appended in the base:
- `_COMMON_STYLE_FOOTER` (all seven): non-technical audience, evidence as a single direct quote, a per-field length budget (a card is a notification, ~80 words total, 120 ceiling: one-sentence remediation outlook, one quote, 2–3 sentence explanation, one-sentence next step — the smoke-test reports averaged ~200 words per card, which is too long for the two-column card grid and for phones), and the product's core calibration rule. *Revised 2026-09-06: the rule is now **recall over precision** for the decision of **whether** to raise a finding — err toward raising a well-evidenced issue (framed as a question when materiality is a genuine judgment call) rather than staying silent — while **precision** is retained for how hard a finding hits (severity, `not_fixable`, verdict) and evidence grounding is never relaxed. This reverses the original "precision over recall / when in doubt, return an empty findings array," per Nicky's decision in circuit-prds PR #23 (PRD 5 §Confidence Calibration).*
- `_LIMITATION_AWARE_FOOTER` (only the four PRD 6 computation-native reviewers: size_and_variance, missing_data, outliers, data_visualization): these categories ideally need the raw dataset, which v1 doesn't have, so the prompt requires them to state what they *couldn't verify* — and explicitly forbids setting `not_fixable=true` just because the reviewer couldn't verify something from text. The three PRD 5 prose-native reviewers (measurement, dgp, causality) ship at full confidence without it.
- `data_visualization` is the only reviewer with `multimodal = True`; `build_user_content()` appends a base64 image block when a figure was uploaded.

**LLM call shape** (both the base class and the context reviewer): Opus (`settings.reviewer_model`) with `thinking={"type": "adaptive"}` and `output_config={"format": {"type": "json_schema", ...}, "effort": <effort>}` — the API is *forced* to return JSON matching `OUTPUT_SCHEMA`, so parsing is `json.loads` plus defensive enum coercion, not free-text scraping. Effort is `settings.reviewer_effort` for the seven critique reviewers (default `medium`: at `high` the successful calls sat at p50 73 s / p90 103 s against the 120 s timeout on real submissions) and `settings.context_reviewer_effort` for the gate (also `medium`: the gate classifies and extracts rather than deliberates, and Phase 1 is serial, so its ~40-50 s at high was all user wall-clock); `review(inp, effort=...)` overrides it for one call, which the dispatcher uses on the post-timeout retry. An empty `reasoning_summary` is treated as a `schema_error` because PRD 3 requires it non-empty (the chat agent depends on it).

**One workaround to know:** the context reviewer's `extracted_context` is a JSON **string inside** the JSON schema, parsed by `_parse_extracted_context()`, rather than a nested object schema (noted in `context_reviewer.py`; nested schemas were avoided per PRD 4a implementation notes). Borderline gate calls err toward acceptance per PRD 4a.

## 0.6 Observability: `prompt_hash` and `app_version`

Two stamps ride along with every logged result:
- **`prompt_hash`** (`app/reviewers/_prompt_version.py`): `sha256(fully-assembled system prompt)[:12]`, computed at reviewer construction. Why not just the git SHA? Because an edit to a shared footer changes all seven reviewers' effective prompts *without touching their files* — the hash catches that automatically; a commit SHA wouldn't localize it. The chat agent hashes only its static prompt, not the per-session context block (same convention). **Never remove or bypass this when editing prompts.**
- **`app_version`** (`app/version.py`): resolved once per process; prefers a `GIT_SHA` env var (for containers with no `.git`), falls back to `git rev-parse`, silently `None` if neither works. The deploy segment must set `GIT_SHA` (there's a TODO in the file with the exact options).

Together these let a logged reviewer result be traced to the exact prompt text and code revision that produced it — the foundation the (human-owned) evaluation work will stand on.

## 0.7 Two SSE streams, two transports — and why sessions are in-memory

SSE (Server-Sent Events) is one-directional HTTP streaming: the server keeps the response open and writes `event: <name>\ndata: <json>\n\n` frames. Circuit has **two logically distinct streams** (Tech Spec XC-6):
- **Stream A** (`POST /api/submissions`, `app/api/submissions.py`): the response body *of the POST itself*. One-shot; closes at the terminal event (`report`, `context_rejected`, `error`, or `review_failed`). Because it's a POST with a multipart body, the browser must read it via `fetch()` + `ReadableStream` — the native `EventSource` API is GET-only.
- **Stream B** (`GET /api/sessions/{id}/stream` + `POST .../messages`, `app/api/sessions.py`): the chat. The GET is a persistent `EventSource`; the POST returns `202 Accepted` immediately and fires `process_message()` as a background task, whose output chunks are pushed onto the session's `asyncio.Queue` and drained by the GET stream. This queue is the decoupling point between "message received" and "response streamed."

Supporting decisions:
- **Heartbeat + eviction:** the Stream B loop yields `: keepalive` every 15 s; eviction runs in a `finally` block around the loop, so it fires on every connection-close path — `asyncio.CancelledError`, `GeneratorExit`, or a normal return — and the exception still propagates (a bare `except CancelledError` would swallow it). Sessions therefore die with the connection — by design (PRD 4): chat state is cheap to lose and expensive to persist.
- **`session_store`** (`app/dispatcher/session_store.py`) is a module-level singleton dict — fine because the Tech Spec fixes v1 at **one Fly Machine, one process**. If that ever changes, this is the first thing that breaks; any horizontal scaling requires externalizing session state.
- The chat agent (`app/chat/agent.py`, Sonnet on `settings.chat_model`) answers **solely** from `_build_context_block()` — context-reviewer output + reviewer reasoning summaries + the report. It never sees the raw submission. The context block carries `cache_control: {"type": "ephemeral", "ttl": "1h"}` so repeat turns hit the Anthropic prompt cache across idle gaps. The **1-hour** TTL (not the 5-minute default) is a deliberate cost trade per PRD 4b §Prompt Caching, worth spelling out because the write premium looks like a loss: a 1-hour cache *write* costs 2× base input vs 1.25× for the 5-minute default, but a cache *read* costs ~0.1× and **refreshes the entry's timer for free**, so the ~0.75×-of-prefix premium on the one write is repaid the first time a user returns after a 5–60 min gap — a full re-write (1.25×) turned into a cheap read (0.1×). That 5–60 min idle-return is exactly what the no-idle-timeout session lifecycle produces (a reader who steps away and comes back with a follow-up), so the trade is net-positive from the first such return; every later one is pure savings. The only residual penalty is a single re-write if a user comes back after >1 hour, which is bounded and rare. (Concretely, at Sonnet 4.6's $3/M input and a ~10K-token prefix: the premium is ~2¢ paid once per session, each avoided re-write saves ~3.5¢.) On any exception it logs server-side and emits an SSE `error` event rather than persisting a fake assistant turn or breaking the stream.
- Progress events use a fixed `total: 8` (1 context + 7 critique) and are category-agnostic in the UI per PRD 10 (the category field is carried for diagnostics, not display).

## 0.8 Database conventions (PRD 9)

- **`app/db/schema.sql` is the single source of truth.** It's idempotent (enums created in `DO $$ ... $$` blocks guarded by existence checks; `CREATE TABLE IF NOT EXISTS`) so re-running it is always safe. **Migrations are additive**, appended at the bottom as `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` — there is no migration tool (no Alembic); don't introduce one without a decision note here.
- **Thin repos** (`app/db/repos/`): each is just parameterized SQL via an `asyncpg` pool — no ORM. `reviewer_log` is **long, not wide**: one row per (request_id, category), written with `ON CONFLICT ... DO UPDATE` (an "upsert") so a retry overwrites rather than duplicates. Findings are stored as a JSONB array *inside* the row — flexible, but it means individual findings have no stable ID (feedback will key on request_id + category + finding index, per PRD 10).
- **Enum discipline:** the Python enums in `app/models/output.py` and the Postgres enum types in `schema.sql` must stay in sync by hand. Adding a status or category means touching both.
- **Input/output separation:** raw user input lives in `submission_text`/`submission_attachments`; reviewer output in `context_log`/`reviewer_log`/`critique_log`. This exists so the 12-month anonymization scrub (PRD 9, not yet built) can null inputs without touching results. There is deliberately **no `final_report` blob** — the report is reassembled from `reviewer_log` rows + `critique_log` report-level fields (Tech Spec XC-1).
- The connection pool (`app/db/connection.py`) is a lazy module-level singleton, warmed at startup via FastAPI's `lifespan` hook in `app/main.py`.

## 0.9 Deviations from the PRDs, as built (read before trusting a PRD detail)

1. **Reviewer timeout** — 120 s in `config.py` (raised from 60 s empirically), against PRD 4's ~60 s aspiration.
2. **Accepted file types** — `ACCEPTED_REPORT_MIME_TYPES` in `models/input.py` is far narrower than PRD 2's exhaustive extension list (e.g., no `.odt`, `.rtf` variants, `.tex`…). Note also Gate 1 checks browser-supplied MIME types, not file extensions as PRD 2 words it.
3. **Verdict nuance** — `derive_verdict()` in `aggregator.py` returns `needs_revision` for *any* finding (critical-fixable or standard), `walk_away` only for critical+not_fixable, `usable` only for zero findings — a faithful but simplified reading of PRD 3; the two loops make the precedence explicit.
4. **Placeholders awaiting later segments:** `user_id` is always `None` (no auth); `capture_source` always `"web_form"`; `harness_run_id` always `None`; the report `permalink` is a fabricated `/r/{request_id}` path with no page behind it; attachments are held in memory only (never written to `submission_attachments` or Storage); CORS is `allow_origins=["*"]`; `APP_VERSION` is `None` in any container without `.git`.

## 0.10 House style — rules for every future segment

1. **Reviewer behavior changes are prompt changes.** Touch `_critique_base.py` only for mechanics shared by all seven.
2. **Never retry a timeout.** Retry `api_error`/`schema_error` exactly once. One category failing must not fail the review.
3. **Reviewers return statuses; they don't raise.** Expected failure is data, not an exception.
4. **The dispatcher sees only the Protocols** in `reviewers/interface.py`. New reviewer wiring goes in `build_reviewer_registry()`.
5. **Preserve `prompt_hash` and `app_version` stamping** on every LLM call and submission.
6. **Schema changes are additive**, appended to `schema.sql`; keep Python and SQL enums in sync; keep `schema.sql` idempotent.
7. **Stubs before prompts:** validate new pipeline mechanics with a fake implementation behind the real interface before spending tokens.
8. **Yield SSE strings from generators; ignore-unknown-events is the client contract** — new event types are additions, never mutations of existing payload shapes.
9. **Plain-English user-facing errors** — no codes, no jargon (PRD 2/10).
10. **In-memory session state is a single-process assumption.** Anything that must survive a restart goes to Postgres or Storage, not `session_store`.
11. **Consult the governing PRD first** — the code's `PRD N` comments are load-bearing pointers, and §0.9 lists where code and PRD already diverge.

## 0.11 Five-minute orientation

To trace a submission end-to-end, read in this order:
1. `app/api/submissions.py` — multipart parsing → `RawSubmissionInput` (≈45 lines).
2. `app/dispatcher/dispatcher.py::dispatch()` — the whole lifecycle, top to bottom; every `yield _sse(...)` is a UI event.
3. `app/reviewers/_critique_base.py::BaseCritiqueReviewer.review()` — what one reviewer call actually does.
4. `app/dispatcher/aggregator.py` — verdict rules (20 lines).
5. `app/api/sessions.py` + `app/chat/agent.py` — the chat loop and its queue.

To run it: `cd backend && ./run.sh` (needs local Postgres per `.env` and an `ANTHROPIC_API_KEY`), then open `frontend/test_harness.html` in a browser. Apply the schema with `psql $DATABASE_URL -f app/db/schema.sql` (safe to re-run). Models: `app/models/input.py` (what comes in), `app/models/output.py` (everything that comes out).
