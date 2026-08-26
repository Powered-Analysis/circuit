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
