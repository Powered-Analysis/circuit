# Circuit v1 — Segmented Agentic Coding Plan

## Context

Circuit is a skeptical reviewer for AI-generated analysis (FastAPI + async Python backend, seven parallel LLM critique reviewers, SSE streaming, post-report chat). The PRDs in `refs/circuit-prds/v1/` were purpose-built to guide agentic coding; `prd_breakdown.md` defines the tier ordering. The CPO has already built the entire **engine** and is now away for a month. This plan divides the *remaining* work into serial segments, each sized for one coding agent, aligned with the PRD divisions. (The canonical copy lives at `docs/agentic-coding-plan.md` in the repo; this file is synced to it.)

**Already implemented (verified against the code):** Gate 1 validation (PRD 2 backend), output schema + verdict derivation (PRD 3), dispatcher with retry/timeout semantics (PRD 4), context reviewer (PRD 4a), chat agent with prompt caching (PRD 4b), all seven critique reviewers with real prompts (PRDs 5–6), full Postgres schema + thin repos (PRD 9 schema), both SSE streams, config, `prompt_hash` + `app_version` stamping, and `frontend/test_harness.html`.

**Remaining:** tests (none exist); **prompt provenance** — a content-addressed store that makes each reviewer's deterministic input recoverable and per-prompt-versioned (new, Segment 2); **reviewer thinking summaries + an on-demand chat retrieval tool** (new, Segment 3); Supabase migration + auth (PRD 1); deployment (Tech Spec); rate limiting (PRD 8); PRD 9 completion (attachment storage, report permalinks, feedback, retention); error alerting (PRD 11); the real web app (PRD 10); and the Chrome extension (PRD 2 client #2).

**Explicitly out of scope (user decision):** PRD 7 — the ground-truth corpus AND the evaluation suite are solely a human exercise. No agent segment builds eval tooling. Segment 2 exists to give that human eval work a *reproducible, recoverable* prompt-provenance substrate; it does not build the eval harness itself.

**Cross-cutting rules for every segment** (put these in each agent's brief):
- Consult the matching PRD in `refs/circuit-prds/v1/` before implementing; the code's `PRD N` markers point at the governing spec. Treat the submodule as **read-only** — never edit `refs/circuit-prds` directly.
- **PRD change requests are authored up front, not deferred.** The two PRD edits this plan requires are written out in full in **Appendix A** (prompt provenance) and **Appendix B** (thinking summaries + chat tool) at the end of this plan. On approval they are materialized to `docs/prd-change-requests/`. Each is an *executable* instruction file a separate agent runs inside the read-only `circuit-prds` repo, and it is applied there **before** the matching code segment (2, 3) begins — the PRD is the source of truth and moves first.
- Schema changes are additive migrations at the bottom of `backend/app/db/schema.sql` (`ALTER TABLE ... ADD COLUMN IF NOT EXISTS`); keep Pydantic enums in `app/models/output.py` in sync with SQL enums.
- Reviewer prompts are **provenance-tracked** — after Segment 2, editing a prompt changes its content-addressed `prompt_hash` and writes a new recoverable row in the `prompts` table. That's expected, not something to avoid; just never bypass the hashing.
- Reviewers stay opaque async functions behind `app/reviewers/interface.py`; dispatcher/aggregation must not learn reviewer internals.
- Each segment ends with: tests passing (`uv run pytest`), a manual end-to-end check via the dev server + test harness (or the real UI once it exists), a summary of any deviations from the PRD, **and an Engineering Notebook entry (see below)**.

### Engineering Notebook (required, every segment)

The founders are expert in R and versed in Python, but not in the surrounding tooling (pytest, Supabase Auth, Fly.io, React, Chrome extensions). To prevent loss of understanding as agents build serially, every segment **updates `docs/engineering-notebook.md`** in this repo (created by the completed notebook backfill). This lives here, not in `circuit-prds` — it documents engineering decisions one level below the PRDs, and the submodule is read-only product spec.

Each chapter is written for a reader who knows Python/R but not the tool in question, and covers:
- **Decisions** — each significant technical choice made, the alternatives considered, and why this one (e.g., "JWT verified per-request in a FastAPI dependency rather than middleware, because…").
- **Patterns** — the recurring structures introduced and how to recognize them elsewhere in the codebase (e.g., what a pytest fixture is and how ours compose; what a FastAPI dependency is; how an SSE consumer is structured), each anchored to real file paths in this repo.
- **Choices deferred or constrained** — anything punted to a later segment or constrained by a PRD/open question, so a human can pick up the thread.
- **A 5-minute orientation** — "if you need to modify this segment's code, start at file X, the flow is A→B→C."

Rules: intro-level prose, no jargon without a one-line definition. The notebook is a **living document and ground truth, not a log**: each segment adds its own dated chapter *and* updates any earlier section whose decision it supersedes, so the notebook always describes the code as it currently is. Revising a prior decision demands extra caution — re-read the original rationale and governing PRD first, and mark the revision in place with date and reason. Each chapter links to the PRD(s) it implements. Each segment's agent brief should name this as a deliverable with the same weight as the code.

---

## Segment 1 — Test foundation over the existing engine

**PRDs:** none new (protects PRDs 2–6, 4a, 4b behavior). **Why early:** zero tests exist; every later segment modifies the dispatcher, schema, or API surface. **Depends on:** the completed notebook backfill.

Build a pytest suite (asyncio_mode=auto is already configured) that requires no Anthropic API calls:
- **Gate 1** (`dispatcher._gate1_validate`): size/count/MIME limits from `app/models/input.py`, rejection messages, hard-reject of raw-data types.
- **Verdict + aggregation** (`app/dispatcher/aggregator.py`): `derive_verdict` truth table (walk_away = critical AND not_fixable; needs_revision; usable), unavailable-category handling, highest_severity.
- **Dispatcher orchestration** with the existing stubs (`app/reviewers/_stub_base.py`): full 3-phase flow, retry-once on api_error/schema_error, timeout-is-terminal (never retried), partial failure → `UnavailableCategory`, all-fail → review_failed.
- **SSE endpoints** via httpx ASGI transport: Stream A event sequence (progress → report / context_rejected / error), Stream B (message POST → delta → message_complete), session eviction on disconnect.
- **DB layer**: repos against a disposable local Postgres (or a `TESTING` mode that skips persistence — follow whatever pattern is cheapest; the repos are thin).
- Add a stub `ContextReviewer` counterpart if one doesn't exist, so the full pipeline runs offline.
- Wire a GitHub Actions workflow running `uv run pytest` on PRs (this becomes the CI backbone Segment 5 extends).
- Notebook chapter: what pytest is and how this suite is organized (fixtures, asyncio mode, stubs vs real reviewers, how to run one test), written for a Python-versed/R-expert reader.

**Key files:** `backend/app/dispatcher/dispatcher.py`, `aggregator.py`, `session_store.py`, `app/reviewers/_stub_base.py`, `app/api/*.py`, new `backend/tests/`.

---

## Segment 2 — Prompt provenance & content-addressed prompt store

**PRDs:** PRD 9 (schema additions); supports PRD 7 (eval reproducibility). **Depends on:** Segment 1 (tests protect the reviewer write path). Pure backend + local Postgres — no Supabase/deploy needed.

**Why:** Eval needs to (a) recognize when two logged reviewer results used the *identical deterministic input*, and (b) **recover the exact prompt text**. Today only a one-way `prompt_hash` of the system prompt is logged — it can group results but not recover them, and it ignores the user-message template and the decoding config. This segment replaces the bare hash with a **content-addressed store**: the hash stays the automatic, per-prompt equality key, but now it dereferences to the actual text, and the deterministic input is captured completely. (Decisions settled with the user: content-addressed store keyed on the per-reviewer assembled *system* prompt; a **separate companion hash** for the user-message template; decoding config recorded as **raw values, not hashed**.)

**The key insight to carry into the notebook:** a content-address is inherently *per-prompt* — `measurement`'s hash moves iff `measurement`'s assembled prompt changes, independent of the other six. A repo commit SHA can't do that; the content hash does it for free.

What it does:
- **New `prompts` table** (content-addressed, recoverable, per-reviewer, **retention-exempt**): `prompt_hash` TEXT PK (sha256 of the reviewer's fully-assembled *system* prompt — existing `hash_prompt` semantics), `reviewer_category`, `system_prompt_text` (the recoverable prompt — fixes the one-way problem), `user_template_hash` + `user_template_text` (the deterministic user-message wrapper, not the submission), and raw decoding config columns `model` / `effort` / `thinking_display` / `max_tokens` / `output_schema` (JSONB). `first_seen_at`.
- **Refactor the user-message template into a hashable constant** in `_critique_base.py`: today `build_user_message` inlines the f-string; extract the scaffolding into a module constant (e.g. `_USER_MESSAGE_TEMPLATE`) so its hash is stable and computed once (shared across all seven reviewers, since the wrapper is common). `build_user_message` fills the constant.
- **Hashes:** keep `prompt_hash = hash_prompt(system_prompt)` (per reviewer); add `user_template_hash = hash_prompt(_USER_MESSAGE_TEMPLATE)` (module-level). Reuse `app/reviewers/_prompt_version.py::hash_prompt` unchanged.
- **`reviewer_log` gets a `user_template_hash` column** (additive) so each result records both identities. Eval groups by `(prompt_hash, user_template_hash)` and joins to `prompts` for text + config. Apply the same to `context_log` / the context reviewer (its prompt is deterministic input too). The chat agent is out of scope here (it is an explainer, not part of eval).
- **Write path:** new thin repo `app/db/repos/prompts.py` with `ensure_prompt(...)` doing an upsert (`ON CONFLICT (prompt_hash) DO NOTHING`), called alongside the existing `write_reviewer_log` / `write_context_log`. Keep the FK **soft** (no strict constraint) to avoid insert-order coupling — matches the thin-repo, additive style.
- **Retention:** the `prompts` table holds Circuit's own prompts, not user data — **explicitly exempt it from the 12-month anonymization scrub** (Segment 7 must skip it). Note it in the schema comment and the notebook. Nice property: prompt text is safe to keep forever.
- **Documented assumption (config drift):** in v1 the decoding config is global (from `config.py`) and uniform across reviewers, so a stable `prompt_hash` maps to a stable config. If config ever becomes per-reviewer or changes without a prompt change, revisit whether it should be part of the row identity. Record this in the notebook and the PRD-change file.

**PRD change request (authored now — Appendix A):** applied to `circuit-prds` before this segment's code begins. It adds the `prompts` table + `user_template_hash` columns to PRD 9 and the ER diagram, states the retention exemption, and adds the PRD 7 reproducibility note.

**Tests:** `prompt_hash` identical across two *different* submissions (proves submission-independence); `user_template_hash` stable; upsert dedup; config recorded raw; recovery (`prompt_hash` → text) round-trips; the retention scrub skips `prompts`.

**Notebook chapter:** content addressing for the R/Python reader (what "content-addressed" means; why the hash *is* the per-prompt version; recoverable vs. one-way; why config is raw not hashed; the config-drift assumption). **Amend** Chapter 0 §0.6 (the `prompt_hash` section), which currently describes the bare one-way hash.

**Key files:** `backend/app/db/schema.sql`, `app/reviewers/_critique_base.py` (template constant + template hash + config surfacing), `app/reviewers/context_reviewer.py`, new `app/db/repos/prompts.py`, `app/db/repos/reviewer_log.py` + `context_log.py` (new column), `app/models/output.py` (carry `user_template_hash` on results), dispatcher write path.

---

## Segment 3 — Reviewer thinking summaries + on-demand chat retrieval tool

**PRDs:** relaxes PRD 4b (permit one scoped retrieval tool), PRD 6 (reviewers emit summarized thinking), PRD 9 (schema + retention), PRD 4 (chat runs a bounded tool loop). **Depends on:** Segment 1 (tests) and Segment 2 (shares the reviewer write path & schema — sequence after 2 to avoid conflicts). Pure backend + local Postgres.

**Why:** The chat agent should answer "how did the reviewer reach this conclusion?" by retrieving each reviewer's *thinking summary* — the model's reasoning process, distinct from `reasoning_summary` (the conclusion). Reality check confirmed against the Anthropic API: **Opus 4.8 never returns verbatim chain-of-thought**; the achievable artifact is a *summarized* thinking block via `thinking: {display: "summarized"}`. These are large and only sometimes needed, so they are **not** baked into the chat's cached prefix — the chat agent fetches them **on demand via a real tool call to Postgres** (the user's explicit preference).

**Gating spike (first task, before any build):** one live call with `thinking={"type":"adaptive","display":"summarized"}` on Opus 4.8, confirming the returned thinking summaries are substantive enough to persist and surface. If they come back thin or empty, **STOP and report to the user** — the feature's value depends on this. Record the spike result in the notebook regardless.

What it does (assuming the spike passes):
1. **Reviewer capture (PRD 6):** set `display: "summarized"` in `_critique_base.py` (and the context reviewer); read the `thinking`-type content block(s) alongside the existing structured-output `text` block; capture the summarized text. `prompt_hash` is unaffected (system prompt unchanged); the `display` change is decoding config, already recorded raw in the `prompts` table (Segment 2) — so flipping omitted→summarized shows up there, coherently.
2. **Persistence + retention (PRD 9):** new additive column `reviewer_log.thinking_summary` (and `context_log.thinking_summary`). Retention: thinking summaries carry **higher privacy risk** than reasoning summaries (more likely to echo submission specifics) — default to **anonymizing (null) at the 12-month scrub**, aligning with PRD 9 Q9-11's treatment of `reasoning_summary`. Note in schema + notebook; Segment 7's scrub must handle it.
3. **Chat agent Postgres tool (PRD 4b relaxation + PRD 4):** give the chat agent exactly one scoped, read-only tool — `get_reviewer_thinking(category)` (enum of the seven categories). Executor queries `reviewer_log.thinking_summary WHERE request_id = <session.request_id> AND category = <category>` via the existing pool + a new repo method. Convert `process_message` from a single stream to a **tool-use loop**: call the model with the tool; on `tool_use`, run the query, return the `tool_result`, continue until `end_turn`; stream the final text to the `response_queue` (frontend still sees `delta` + `message_complete`). Keep the reasoning summaries in the cached prefix (small, always relevant) and fetch thinking summaries only when the model calls the tool (large, lazy) — this preserves the prompt cache and controls cost.
   - **Safety boundary (keeps the relaxation narrow):** the tool accepts only the seven categories and only reads `thinking_summary` for the *current session's* `request_id` — no arbitrary SQL, no cross-session access, no other tables. It reads from Postgres (durable `reviewer_log` rows) even though the session is in-memory; the `request_id` links them.
4. **SSE contract:** unchanged (the loop is server-side). Note the tool round-trip adds latency before the first token; confirm heartbeats/streaming still behave.

**PRD change request (authored now — Appendix B):** applied to `circuit-prds` before this segment's code begins. It relaxes the PRD 4b tool-call Non-Goal for one scoped retrieval tool, adds summarized-thinking capture to the reviewers (PRD 4a/5/6), adds the `thinking_summary` columns + retention to PRD 9, and notes the bounded chat tool-loop in PRD 4.

**Tests** (mock the Anthropic client): reviewer captures + persists `thinking_summary`; chat tool executor returns the right row; the tool loop terminates and streams a final message; the tool rejects an unknown category and refuses any request_id other than the session's; the retention scrub nulls `thinking_summary`.

**Notebook chapter:** what "tool use" is (the model requests a function, the app runs it, feeds the result back — a loop); why on-demand rather than in the cached prefix; the summarized-not-verbatim reality of Opus thinking; the scoped-tool safety boundary. **Amend** Chapter 0 §0.7 (which currently states the chat agent answers "solely" from the in-memory context block) and the deviations note.

**Key files:** `app/reviewers/_critique_base.py` (display + thinking capture), `app/reviewers/context_reviewer.py`, `app/db/repos/reviewer_log.py` + `context_log.py` + `schema.sql` (column), `app/chat/agent.py` (tool loop), new repo method for the tool query, `app/models/output.py` (`thinking_summary` on `ReviewerResult`).

---

## Segment 4 — Supabase migration + Authentication (PRD 1)

**PRDs:** PRD 1, Technical Architecture Spec. **Depends on:** Segment 1.

- Point `DATABASE_URL` at Supabase Postgres; apply `schema.sql`; verify the asyncpg pool (`app/db/connection.py`) works against Supabase (the `.env.example` Supabase placeholders already exist in `app/config.py`).
- Implement PRD 1 auth: Supabase Auth (email+password + Google OAuth) with **open self-service signup**. Backend verifies the Supabase JWT on every API call; first authenticated request creates the `authorized_users` row (no pre-approval). Denylist enforcement: only explicit `is_active = false` blocks, checked on **every request** (deactivation is immediate mid-session, per Q1-3). 7-day session persistence is Supabase-side config.
- Add auth dependency to Stream A, Stream B, and message endpoints; stamp `user_id` onto `submissions`.
- Keep a dev-mode bypass (env flag) so the test harness and pytest suite still work locally without Supabase.
- Tests: JWT verification, first-login row creation, deactivated-user rejection on every endpoint.

**Key files:** `app/config.py`, `app/db/connection.py`, new `app/auth/` module, `app/api/submissions.py`, `app/api/sessions.py`, `schema.sql` (authorized_users/user_profiles already exist).

---

## Segment 5 — Deployment: Fly.io + CI (Tech Spec)

**PRDs:** Technical Architecture Spec. **Depends on:** Segment 4 (deploys against Supabase). **Why now:** every later segment verifies against real infrastructure.

- Dockerfile (uv-based build, Python 3.12, uvicorn on :8080) with `ARG GIT_SHA` → env, resolving the TODO in `app/version.py`.
- `fly.toml`: single shared-cpu-1x Machine, 512 MB, region iad, perpetual (no auto-stop), no Volume. Serve the SPA from the same container (static mount — placeholder until Segment 9).
- Secrets via `fly secrets set` (ANTHROPIC_API_KEY, DATABASE_URL, SUPABASE_*). No secrets in git.
- GitHub Actions deploy workflow (extend Segment 1's CI): test → build with GIT_SHA → `fly deploy`. One production app + a dev/staging app per Tech Spec A-3.
- Verify: submit through the deployed app via test harness; confirm `app_version` is stamped with the image SHA and SSE streams survive Fly's proxy.

**Key files:** new `Dockerfile`, `fly.toml`, `.github/workflows/`, `app/version.py`, `run.sh` untouched for local dev.

---

## Segment 6 — Rate limiting & request lifecycle (PRD 8)

**PRDs:** PRD 8. **Depends on:** Segment 4 (keys on `user_id`).

- Atomic check-and-increment on the existing `rate_limits` table (single SQL statement or transaction — must survive concurrent submissions at the boundary without double-spending).
- Default 10 submissions/user/day, fixed UTC-midnight reset; per-user operator override via SQL takes effect immediately (read limit from the row, no code change).
- Enforce in Stream A before Gate 1; log rate-limited attempts to `critique_log`-adjacent status per PRD 8 (`rate_limited` status). Plain-English error with reset countdown in the SSE error event.
- Expose remaining-count (e.g., a small `GET /api/limits` or include it in responses) for the PRD 10 rate-limit badge.
- Tests: boundary atomicity (concurrent submissions at n=9), UTC reset, override honored.

**Key files:** `app/api/submissions.py`, `app/dispatcher/dispatcher.py`, new `app/db/repos/rate_limits.py`, `schema.sql`.

---

## Segment 7 — PRD 9 completion: attachments, report permalinks, feedback, retention

**PRDs:** PRD 9, plus Tech Spec XC-1/XC-10. **Depends on:** Segments 4–5 (Supabase Storage, deployed staging).

Four sub-deliverables:
1. **Attachment storage:** backend issues Supabase Storage signed upload URLs (frontend uploads direct, no byte-proxying); write `submission_attachments` rows on completion. Add `capture_source` (`web_form | extension`) to submissions per PRD 2/9. Dispatcher's data-viz reviewer fetches figure bytes from Storage.
2. **Report persistence + permalink:** on report assembly, persist a pre-rendered HTML report to Supabase Storage keyed by hashed `request_id` (XC-1: there is deliberately no `final_report` blob in Postgres). Add `GET /api/reports/{request_id}` (auth-gated) serving it, plus a light in-account submission-history list endpoint (v1 scope per Tech Spec).
3. **User feedback:** endpoints writing the existing `user_feedback` table — finding votes keyed by (request_id, category, finding_index), chat votes keyed by chat_log.id; votes changeable.
4. **Retention & deletion:** 12-month anonymization scrub (null inputs, clear storage URLs) as a scheduled job (Fly cron/scheduled Machine or in-process scheduler — pick simplest), and a user-triggered full-deletion endpoint. Draft the <100-word plain-English disclosure copy as a placeholder for PRD 10 (final copy is a human decision, Q9-5). **Cross-segment:** the scrub must **skip the `prompts` table** (Segment 2, Circuit's own prompts) and **anonymize `reviewer_log.thinking_summary` / `context_log.thinking_summary`** (Segment 3) alongside the existing reasoning-summary treatment.

**Key files:** `app/dispatcher/dispatcher.py`, `aggregator.py`, new `app/db/repos/{attachments,feedback}.py`, new storage client module, new API routes, `schema.sql`.

---

## Segment 8 — Error logging & dev notification (PRD 11)

**PRDs:** PRD 11. **Depends on:** Segment 1 (dispatcher tests). Small, self-contained.

- In-process, fire-and-forget notifier called by the dispatcher on terminal reviewer failure (retries exhausted). Never blocks or fails the request path.
- Severity classes: single-reviewer (normal), submission-fatal (all reviewers or context failed → high priority), systemic (same category failing across submissions / error spike → high priority).
- Throttle normal-priority by (surface, status) in a 5-min rolling window (in-memory state is fine on a single Machine); high-priority bypasses; dedup identical failures. Alert payload: request_id, category, status, error_detail, attempt count, timestamp.
- Channel: Slack webhook; mute via env var; delivery failure logged with one retry max.
- Explicit non-errors: `no_findings`, `inconclusive`, successful context rejection.
- Tests: classification matrix, throttle window, non-blocking behavior.

**Key files:** new `app/notify/` module, `app/dispatcher/dispatcher.py` (hook terminal-failure path), `app/config.py` (webhook URL, mute flag).

---

## Segment 9 — Web app part 1: SPA scaffold, submission, loading, report (PRD 10)

**PRDs:** PRD 10 (+ PRD 2 web-form surface, PRD 3 rendering rules). **Depends on:** Segments 4–7 (auth, deploy, permalinks, feedback endpoints).

- **Stack (decided in Tech Spec A-6/Q10-1):** React SPA with TypeUI component library (fallback: React + Tailwind + headless components), built into static assets served from the same Fly container. Replaces nothing — `test_harness.html` stays as a dev tool.
- **Auth surface:** Supabase Auth sign-in/up (email+password, Google), session consumed on all API calls.
- **Submission interface:** textarea with live character counter (50k), drag-drop uploads with inline per-file extension/size rejection (client-side preview checks; server remains authoritative), submit disabled with explanation while invalid, rate-limit badge (Segment 6 endpoint), privacy disclosure (first-session modal + compact notice, copy from Segment 7).
- **Loading state:** category-agnostic progress bar driven by Stream A `progress` events via `fetch()` + `ReadableStream` (not EventSource — multipart POST). Ignore unknown SSE event names (forward-compat, XC-6).
- **Report:** verdict in dominant type at top; findings sorted Critical-first, not-fixable first within tier; `FindingCard` renders all five pieces at once (category badge, severity with color+icon+text, remediation outlook, evidence quote, explanation, next step) plus thumbs up/down; per-category outcome states (no-findings, insufficient info/unavailable, technical failure); flat report-level disclaimer for the four computation-native categories; Walk Away distinct-not-alarmist; zero-finding canonical copy + expandable "What did Circuit check?"; copy-to-clipboard export (excludes extracted context, XC-9).
- Composite components per PRD 10: `SubmissionInterface`, `LoadingState`, `ReportSummary`, `FindingCard`, `WalkAwayCard`, `UnavailableCategoryNotice`.

**Key files:** new `frontend/` app (Vite + React + TypeScript suggested), Fly static serving config, minor backend CORS/static changes in `app/main.py`.

---

## Segment 10 — Web app part 2: chat, feedback, history, polish (PRD 10)

**PRDs:** PRD 10, PRD 4b UI contract. **Depends on:** Segment 9.

- **Chat:** `ChatThread`/`ChatInput` labeled "Ask about this review"; four static starter chips (click = auto-submit); Stream B via persistent `EventSource`, rendering `delta`/`message_complete`; per-message thumbs up/down bound to `chat_log_id`; chat visually subordinate to the report. (The Segment 3 thinking-summary tool is server-side and invisible here — the frontend still just consumes `delta`/`message_complete`.)
- **Session-expired state:** after Machine restart, next interaction shows input-disabled inline message with resubmission guidance (report stays visible via permalink). No idle timeout.
- **Report recovery:** permalink route rendering the stored report (Segment 7 endpoint) + light in-account submission-history view; "delete my data" settings control (Segment 7 endpoint).
- **Polish:** mobile single-column, WCAG 2.1 AA (contrast, keyboard nav, screen-reader labels), last-2-versions browser support, modest page weight.
- End-to-end verification of the full user flow on staging: sign in → submit → progress → report → chat → vote → permalink return.

---

## Segment 11 — Chrome extension (PRD 2, client #2)

**PRDs:** PRD 2 capture-surface spec, PRD 1 Q1-1 token grant. **Depends on:** Segments 4, 9 (auth + web app to hand off into). Sequenced last per user decision.

- **Spike first (PRD 2 mandate):** before UI work, confirm both capture modes — highlight-text and region-screenshot — work on ChatGPT, Claude, Gemini, Perplexity. Report findings before building.
- Two user-initiated capture modes: highlighted text → *analysis text* (real characters, no OCR); region screenshot → *figure*. No background scraping.
- **Handoff:** capture pre-fills the Circuit web app's editable submission form (not a click-through submit); user fixes formatting then submits. Same Gate 1/Gate 2 validation — the extension is a client of the same contract, no new validation path. Stamp `capture_source = extension`.
- **Auth:** one-time token grant — web app hands the Supabase session to the extension, stored in `chrome.storage.local`, extension owns token refresh; deactivation still enforced server-side per request.
- **Canary:** scheduled (weekly) Playwright job that logs into each target site with a test account, runs capture rules, asserts sane extraction, alerts (Segment 8 Slack webhook) on failure. Decoupled from PRs.
- Deliverables: extension source in the repo (e.g., `extension/`), Web Store packaging notes, canary workflow.

---

## Segment order & dependency summary

| # | Segment | PRDs | Hard dependencies |
|---|---------|------|-------------------|
| 1 | Test foundation | — | notebook backfill (complete) |
| 2 | Prompt provenance & content-addressed store | 9 (supports 7) | 1 |
| 3 | Thinking summaries + chat Postgres tool | 4b, 6, 9, 4 | 1, 2 |
| 4 | Supabase + Auth | 1, Tech Spec | 1 |
| 5 | Fly.io deploy + CI | Tech Spec | 4 |
| 6 | Rate limiting | 8 | 4 |
| 7 | PRD 9 completion (attachments, permalinks, feedback, retention) | 9, XC-1/10 | 4, 5 |
| 8 | Error alerting | 11 | 1 |
| 9 | Web app: submit + report | 10, 2, 3 | 4–7 |
| 10 | Web app: chat + history + polish | 10, 4b | 9 |
| 11 | Chrome extension + canary | 2, 1 (Q1-1) | 4, 9 |

("PRDs" column = PRD numbers; "Hard dependencies" = segment numbers.) Segments **2 and 3** (engine observability) need only Segment 1 and can run before the Supabase/deploy track — they're pure backend against local Postgres. Segments **6, 7, 8** are order-flexible among themselves once Segments 4–5 exist. PRD 7 (corpus + eval suite) is human-owned and appears in no segment; Segment 2 builds the provenance substrate it will rely on.

## Verification

- Every segment: `uv run pytest` green, the Engineering Notebook updated in `docs/engineering-notebook.md`, plus a manual flow through the dev server (`backend/run.sh`) with `frontend/test_harness.html` until Segment 9, the real UI after.
- Segments 2–3 (engine): verify against **local Postgres with mocked Anthropic responses** — no cloud needed. Segment 2: prove `prompt_hash` is identical across two different submissions and that text round-trips out of the `prompts` table. Segment 3: run the gating spike first; then confirm the chat agent issues the `get_reviewer_thinking` tool call and streams a grounded answer.
- Segments 5+: verify on the Fly staging app against Supabase.
- Final acceptance (post-Segment 11): full journey on production — sign up, capture from a target AI site via extension, submit, watch progress, read report, ask "how did you conclude X?" and see the chat pull the thinking summary, vote, revisit permalink, hit the rate limit, confirm Slack alert on a forced reviewer failure.