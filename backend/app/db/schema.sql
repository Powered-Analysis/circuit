-- Circuit v1 — Postgres schema
-- Apply: psql $DATABASE_URL -f app/db/schema.sql
-- Safe to re-run: tables use IF NOT EXISTS; types use DO blocks.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ── Enum types (idempotent via DO blocks) ─────────────────────────────────────

DO $$ BEGIN CREATE TYPE context_rejection_type AS ENUM (
    'raw_data', 'conversational_prompt', 'non_analytical',
    'incoherent', 'not_english', 'other'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE context_status AS ENUM (
    'success', 'timeout', 'schema_error', 'api_error', 'extraction_error'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE critique_status AS ENUM (
    'in_progress', 'complete', 'partial_failure', 'failed', 'rate_limited'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE verdict_enum AS ENUM (
    'good_to_go', 'needs_revision', 'walk_away'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE severity_enum AS ENUM (
    'critical', 'standard'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE reviewer_category AS ENUM (
    'measurement', 'dgp', 'causality',
    'size_and_variance', 'missing_data', 'outliers', 'data_visualization'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE reviewer_status AS ENUM (
    'success', 'timeout', 'schema_error', 'api_error', 'no_findings', 'inconclusive'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE prompt_reviewer_category AS ENUM (
    'context', 'measurement', 'dgp', 'causality',
    'size_and_variance', 'missing_data', 'outliers', 'data_visualization'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE attachment_type AS ENUM (
    'report', 'figure'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE attachment_validation_status AS ENUM (
    'accepted', 'rejected_size', 'rejected_type', 'rejected_count'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE chat_role AS ENUM (
    'user', 'assistant', 'starter'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE feedback_target AS ENUM (
    'finding'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN CREATE TYPE vote_enum AS ENUM (
    'up', 'down'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- ── Users (Phase 3: Supabase Auth owns auth.users; authorized_users is a denylist) ─

CREATE TABLE IF NOT EXISTS authorized_users (
    email          TEXT PRIMARY KEY,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deactivated_at TIMESTAMPTZ,
    deactivated_by TEXT
);

CREATE TABLE IF NOT EXISTS user_profiles (
    user_id           UUID PRIMARY KEY,
    consent_granted   BOOLEAN NOT NULL DEFAULT TRUE,
    consent_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rate_limits (
    user_id     UUID PRIMARY KEY,
    daily_limit INT NOT NULL DEFAULT 10,
    daily_used  INT NOT NULL DEFAULT 0,
    last_reset  DATE NOT NULL DEFAULT CURRENT_DATE
);

-- ── Submissions (parent) ──────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS submissions (
    request_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id              UUID,
    submitted_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    submission_validated BOOLEAN NOT NULL DEFAULT FALSE,
    rejection_type       TEXT,
    rejection_message    TEXT,
    -- Authoritative value is written by create_submission from
    -- settings.reviewer_model (#88); this DEFAULT is only a fallback for a
    -- direct INSERT that omits the column.
    model_version        TEXT NOT NULL DEFAULT 'claude-opus-4-8',
    capture_source       TEXT NOT NULL DEFAULT 'web_form',
    harness_run_id       TEXT,
    app_version          TEXT  -- git SHA of the running code at submission time
);

CREATE TABLE IF NOT EXISTS submission_text (
    request_id UUID PRIMARY KEY REFERENCES submissions(request_id) ON DELETE CASCADE,
    input_text TEXT
);

-- ── Context reviewer ──────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS context_log (
    request_id        UUID PRIMARY KEY REFERENCES submissions(request_id) ON DELETE CASCADE,
    context_approved  BOOLEAN NOT NULL,
    rejection_type    context_rejection_type,
    rejection_message TEXT,
    analysis_domain   TEXT,
    analysis_type     TEXT,
    extracted_context JSONB,
    review_notices    TEXT[],
    reasoning_summary TEXT,
    thinking_summary  TEXT,
    status            context_status NOT NULL,
    error_detail      TEXT,
    started_at        TIMESTAMPTZ NOT NULL,
    completed_at      TIMESTAMPTZ NOT NULL,
    latency_ms        INT NOT NULL,
    reviewer_backend  TEXT NOT NULL,
    tokens_in         INT,
    tokens_out        INT,
    prompt_hash       TEXT  -- sha256(system_prompt)[:12], pins the exact prompt text used
);

-- ── Critique log (report-level) ───────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS critique_log (
    request_id         UUID PRIMARY KEY REFERENCES submissions(request_id) ON DELETE CASCADE,
    status             critique_status NOT NULL DEFAULT 'in_progress',
    verdict            verdict_enum,
    finding_count      INT,
    highest_severity   severity_enum,
    report_return_time TIMESTAMPTZ,
    latency_ms_token   INT,
    latency_ms_total   INT
);

-- ── Reviewer log ─────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS reviewer_log (
    request_id        UUID NOT NULL REFERENCES submissions(request_id) ON DELETE CASCADE,
    category          reviewer_category NOT NULL,
    status            reviewer_status NOT NULL,
    findings          JSONB,
    reasoning_summary TEXT,
    thinking_summary  TEXT,
    error_detail      TEXT,
    started_at        TIMESTAMPTZ NOT NULL,
    completed_at      TIMESTAMPTZ NOT NULL,
    latency_ms        INT NOT NULL,
    reviewer_backend  TEXT NOT NULL,
    tokens_in         INT,
    tokens_out        INT,
    prompt_hash       TEXT,  -- sha256(system_prompt)[:12], pins the exact prompt text used
    PRIMARY KEY (request_id, category)
);

-- ── Prompts (content-addressed provenance registry, PRD 9 / PRD 7) ─────────────
-- Standalone registry keyed by prompt_hash (not request_id) — not a child of submissions,
-- since it holds Circuit's own reviewer prompts, never user data, and is therefore exempt
-- from the 90-day retention scrub (app/db/repos/retention.py never touches this table).
-- reviewer_log.prompt_hash / context_log.prompt_hash are SOFT references into this table
-- (no hard FK, to avoid write-ordering coupling between prompt registration and result
-- persistence). Upserted on first sight of each assembled prompt.

CREATE TABLE IF NOT EXISTS prompts (
    prompt_hash        TEXT PRIMARY KEY,
    reviewer_category  prompt_reviewer_category NOT NULL,
    system_prompt_text TEXT NOT NULL,
    user_template_hash TEXT,
    user_template_text TEXT,
    model              TEXT,
    effort             TEXT,
    thinking_display   TEXT,
    max_tokens         INT,
    output_schema      JSONB,
    first_seen_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── Attachments ───────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS submission_attachments (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id        UUID NOT NULL REFERENCES submissions(request_id) ON DELETE CASCADE,
    attachment_type   attachment_type NOT NULL,
    storage_url       TEXT,
    original_filename TEXT NOT NULL,
    mime_type         TEXT NOT NULL,
    size_bytes        INT NOT NULL,
    position          INT NOT NULL,
    validation_status attachment_validation_status NOT NULL DEFAULT 'accepted',
    uploaded_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_attachments_request_position
    ON submission_attachments (request_id, position);

CREATE INDEX IF NOT EXISTS ix_attachments_type
    ON submission_attachments (attachment_type);

CREATE INDEX IF NOT EXISTS ix_attachments_uploaded_at
    ON submission_attachments (uploaded_at);

CREATE INDEX IF NOT EXISTS ix_attachments_storage_url
    ON submission_attachments (storage_url)
    WHERE storage_url IS NOT NULL;

-- ── Chat log ──────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS chat_log (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id         UUID NOT NULL REFERENCES submissions(request_id) ON DELETE CASCADE,
    turn_index         INT NOT NULL,
    role               chat_role NOT NULL,
    content            TEXT NOT NULL,
    cache_read_tokens  INT,
    cache_write_tokens INT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    prompt_hash        TEXT  -- sha256(_SYSTEM_PROMPT)[:12]; assistant turns only, NULL for user/starter
);

-- ── User feedback ─────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS user_feedback (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id        UUID NOT NULL REFERENCES submissions(request_id) ON DELETE CASCADE,
    target_type       feedback_target NOT NULL,
    reviewer_category reviewer_category,
    finding_index     INT,
    chat_log_id       UUID REFERENCES chat_log(id) ON DELETE CASCADE,
    vote              vote_enum NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_finding_feedback
    ON user_feedback (request_id, reviewer_category, finding_index)
    WHERE target_type = 'finding';

-- ── Additive migrations (safe to re-run against an already-created database) ──
-- app_version / prompt_hash: repo + prompt version tracking for a given run (PRD 9 addendum).

ALTER TABLE submissions  ADD COLUMN IF NOT EXISTS app_version TEXT;
ALTER TABLE context_log  ADD COLUMN IF NOT EXISTS prompt_hash TEXT;
ALTER TABLE reviewer_log ADD COLUMN IF NOT EXISTS prompt_hash TEXT;
ALTER TABLE chat_log     ADD COLUMN IF NOT EXISTS prompt_hash TEXT;

-- share_slug: opt-in public share link for a report (PRD 10 § Report Recovery,
-- Nicky canonical decision on PR #128 — see conformance issue re: PRD 9 copy).
-- NULL until the owner mints a link on demand; a set slug makes the report's
-- stored HTML fetchable at GET /s/{share_slug} with no auth and no secret in
-- the URL. token_urlsafe(24) is unguessable, so the unique index is integrity
-- insurance, not the access control.
ALTER TABLE submissions  ADD COLUMN IF NOT EXISTS share_slug TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS uq_submissions_share_slug
    ON submissions (share_slug) WHERE share_slug IS NOT NULL;

-- critique_status: rename the dead 'abandoned' value to 'failed' (issue #138 /
-- Nicky's decision) — 'abandoned' was never written to any row, so this is data-safe.
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'critique_status' AND e.enumlabel = 'abandoned'
    ) AND NOT EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'critique_status' AND e.enumlabel = 'failed'
    ) THEN
        ALTER TYPE critique_status RENAME VALUE 'abandoned' TO 'failed';
    END IF;
END $$;

-- verdict_enum: rename 'usable' to 'good_to_go' (Nicky's PR #155 review — the
-- backend's stored/wire value must match the frontend's "Good to Go" display
-- label; this decision is canonical and supersedes PRD 3/9's `usable` wording).
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'verdict_enum' AND e.enumlabel = 'usable'
    ) AND NOT EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'verdict_enum' AND e.enumlabel = 'good_to_go'
    ) THEN
        ALTER TYPE verdict_enum RENAME VALUE 'usable' TO 'good_to_go';
    END IF;
END $$;

-- reviewer_category: rename three reviewers to their product names (issue #87 —
-- reviewer product-name rename). Metadata-only: RENAME VALUE preserves existing
-- critique_log/reviewer_log/user_feedback rows referencing the old labels.
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'reviewer_category' AND e.enumlabel = 'selection_bias'
    ) AND NOT EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'reviewer_category' AND e.enumlabel = 'dgp'
    ) THEN
        ALTER TYPE reviewer_category RENAME VALUE 'selection_bias' TO 'dgp';
    END IF;
END $$;

DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'reviewer_category' AND e.enumlabel = 'correlation_causation'
    ) AND NOT EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'reviewer_category' AND e.enumlabel = 'causality'
    ) THEN
        ALTER TYPE reviewer_category RENAME VALUE 'correlation_causation' TO 'causality';
    END IF;
END $$;

DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'reviewer_category' AND e.enumlabel = 'small_sample_high_variance'
    ) AND NOT EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'reviewer_category' AND e.enumlabel = 'size_and_variance'
    ) THEN
        ALTER TYPE reviewer_category RENAME VALUE 'small_sample_high_variance' TO 'size_and_variance';
    END IF;
END $$;

-- review_notices: non-blocking accept-path transparency signals (PRD 4a / PRD 9 context_log).
ALTER TABLE context_log ADD COLUMN IF NOT EXISTS review_notices TEXT[];

-- context_status: add 'extraction_error' for existing DBs (PRD 4a / issue #76 — docx/rtf ingestion).
ALTER TYPE context_status ADD VALUE IF NOT EXISTS 'extraction_error';

-- thinking_summary: reviewer/context summarized reasoning *process* (PRD 4b § Thinking-Summary
-- Retrieval). reviewer_log's column backs the chat agent's get_reviewer_thinking tool; context_log's
-- is an audit-only parallel (PRD 4b — context_log is a write-only record in v1).
ALTER TABLE reviewer_log ADD COLUMN IF NOT EXISTS thinking_summary TEXT;
ALTER TABLE context_log  ADD COLUMN IF NOT EXISTS thinking_summary TEXT;

-- feedback_target: drop the 'chat_message' value (Nicky's PR #231 review — no
-- deployed database has ever written a chat_message row, per PRD 9 line 186, so
-- the additive-only policy's risk rationale ("defensive on production
-- databases") doesn't apply and a reductive change is safe here). Postgres has
-- no ALTER TYPE ... DROP VALUE, so the type is rebuilt without the value. Both
-- partial indexes on the column are dropped first — Postgres can't validate an
-- index predicate against the column's in-flight type change — and
-- uq_finding_feedback is recreated after; uq_chat_feedback is not, since it
-- filtered on the value being removed. chat_log_id stays — Nicky's comment
-- scoped this to the enum value, not the column.
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'feedback_target' AND e.enumlabel = 'chat_message'
    ) THEN
        DROP INDEX IF EXISTS uq_chat_feedback;
        DROP INDEX IF EXISTS uq_finding_feedback;
        ALTER TABLE user_feedback ALTER COLUMN target_type TYPE TEXT USING target_type::TEXT;
        DROP TYPE feedback_target;
        CREATE TYPE feedback_target AS ENUM ('finding');
        ALTER TABLE user_feedback
            ALTER COLUMN target_type TYPE feedback_target USING target_type::feedback_target;
        CREATE UNIQUE INDEX uq_finding_feedback
            ON user_feedback (request_id, reviewer_category, finding_index)
            WHERE target_type = 'finding';
    END IF;
END $$;

-- original_filename: the 90-day retention scrub (PRD 9 §Data Retention, issue #213)
-- nulls this alongside storage_url — a user-chosen filename can itself be identifying
-- — so the upload-time NOT NULL constraint must be relaxed to allow that post-scrub
-- state. Dropping a constraint that's already dropped is a no-op, so this is safe
-- to re-run.
ALTER TABLE submission_attachments ALTER COLUMN original_filename DROP NOT NULL;

-- chat_log.content: the retention scrub nulls chat message content in place rather
-- than deleting the row (Nicky, PR #230 review — preserves turn_index/role/cache
-- token counts/created_at as class-3 metadata, in line with reviewer_log/context_log's
-- null-and-preserve pattern), so the insert-time NOT NULL constraint must be relaxed
-- to allow that post-scrub state. Dropping a constraint that's already dropped is a
-- no-op, so this is safe to re-run.
ALTER TABLE chat_log ALTER COLUMN content DROP NOT NULL;

-- rate_limits.last_reset default: anchors to the UTC calendar date explicitly
-- (matching app/db/repos/rate_limits.py) rather than relying on the session's
-- `timezone` GUC, which isn't guaranteed under Supabase's transaction pooler
-- (issue #251). This keeps get_status's self-registration INSERT — which
-- relies on this column default rather than an explicit value — correct under
-- that pooler mode too. Re-running SET DEFAULT with the same value is a
-- no-op, so it's safe to re-apply.
ALTER TABLE rate_limits ALTER COLUMN last_reset SET DEFAULT (now() at time zone 'utc')::date;
