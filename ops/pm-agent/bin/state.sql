-- Schema for the PM's persistent ledger at /data/state.sqlite (WAL mode).
-- This is the PM's own memory of what it has asked/found - not a cache of
-- GitHub/Slack state, a cross-reference into it. Additive only: new columns
-- via ALTER TABLE ... ADD COLUMN, matching the main app's schema convention.

PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS briefings (
  date        TEXT PRIMARY KEY,       -- 'YYYY-MM-DD', America/New_York
  slack_ts    TEXT,                   -- Slack message ts, for threaded replies
  content     TEXT NOT NULL,          -- the briefing text/blocks actually posted
  created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS replies (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  briefing_date TEXT NOT NULL REFERENCES briefings(date),
  slack_ts      TEXT NOT NULL,
  author        TEXT NOT NULL,
  text          TEXT NOT NULL,
  processed_at  TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(slack_ts)
);

CREATE TABLE IF NOT EXISTS decisions (
  id           TEXT PRIMARY KEY,      -- 'D-1', 'D-2', ...
  question     TEXT NOT NULL,
  asked_date   TEXT NOT NULL,
  answered_date TEXT,
  outcome      TEXT,                  -- free text once resolved
  status       TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','answered','stale'))
);

CREATE TABLE IF NOT EXISTS prd_traceability (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  prd_ref      TEXT NOT NULL,         -- e.g. 'PRD 8 section 3.2'
  pr_url       TEXT,
  status       TEXT NOT NULL CHECK (status IN ('conforms','code_gap','spec_drift')),
  note         TEXT,
  checked_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS pace (
  date            TEXT PRIMARY KEY,   -- 'YYYY-MM-DD'
  cycles_merged   INTEGER NOT NULL,
  cycles_remaining INTEGER NOT NULL,
  status          TEXT NOT NULL CHECK (status IN ('on_track','behind'))
);

CREATE TABLE IF NOT EXISTS proposals (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  name         TEXT NOT NULL,
  description  TEXT NOT NULL,
  cost_estimate TEXT,
  status       TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed','approved','declined')),
  proposed_date TEXT NOT NULL,
  resolved_date TEXT
);

-- The 9 AI-drafted, unreviewed reviewer/chat prompts (product-manager.md
-- § Prompt-review scheduling). Seeded once via INSERT OR IGNORE so a fixed
-- rotation survives across the PM's cold-start runs instead of relying on
-- it re-deriving progress from free-text briefing history.
CREATE TABLE IF NOT EXISTS prompt_reviews (
  file_path      TEXT PRIMARY KEY,
  status         TEXT NOT NULL DEFAULT 'not_scheduled' CHECK (status IN ('not_scheduled','scheduled','landed')),
  scheduled_date TEXT,
  landed_pr_url  TEXT
);

INSERT OR IGNORE INTO prompt_reviews (file_path) VALUES
  ('backend/app/reviewers/context_reviewer.py'),
  ('backend/app/reviewers/measurement.py'),
  ('backend/app/reviewers/selection_bias.py'),
  ('backend/app/reviewers/correlation_causation.py'),
  ('backend/app/reviewers/small_sample.py'),
  ('backend/app/reviewers/missing_data.py'),
  ('backend/app/reviewers/outliers.py'),
  ('backend/app/reviewers/data_visualization.py'),
  ('backend/app/chat/agent.py');
