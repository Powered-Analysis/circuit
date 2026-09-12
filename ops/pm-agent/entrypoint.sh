#!/usr/bin/env bash
# PM wake flow. Runs once per Fly Machine boot (daily schedule), then the
# process exits and Fly stops the machine. Any uncaught error is caught by
# the trap below, which posts a fallback Slack message so a silent failure
# never looks like "the PM decided there was nothing to say today".
set -uo pipefail

DATA_DIR="/data"
REPOS_DIR="${DATA_DIR}/repos"
PRD_REPO_PATH="${REPOS_DIR}/circuit-prds"
DB="${DATA_DIR}/state.sqlite"
OUT_DIR="$(mktemp -d)/team-output"
export OUT_DIR
export GH_REPO="Powered-Analysis/circuit"
# The PM tier's read/groom credential for this whole run: clone/fetch
# (Contents read), gather-pm-context.sh's gh reads (Issues/PRs/Actions), and
# later the scrubbed Claude env itself. Now scoped to BOTH repos (same shape:
# Issues read/write, Contents/PRs/Actions read) so Claude can read circuit-prds
# PR threads in-process. Push-less by design; circuit-prds *writes* (branch
# push, PR open) ride CIRCUIT_PRDS_WRITE_TOKEN instead.
export GH_TOKEN="${PM_GROOMING_TOKEN:?PM_GROOMING_TOKEN not set}"
CIRCUIT_PRDS_WRITE_TOKEN="${CIRCUIT_PRDS_WRITE_TOKEN:?CIRCUIT_PRDS_WRITE_TOKEN not set}"

# System-wide (not --global, which is root-only) so both root's routine git
# ops below and pmuser's later ones aren't blocked by git's dubious-ownership
# check - /data is a PERSISTENT volume, so a prior run's chown to pmuser (see
# step 5) can leave these root-owned-by-default paths owned by pmuser when
# THIS run's root-run step 1 tries to touch them first.
git config --system --add safe.directory "${REPOS_DIR}/circuit"
git config --system --add safe.directory "$PRD_REPO_PATH"

SLACK_POST="${REPOS_DIR}/circuit/scripts/team/slack-post.sh"

fallback_posted=0
on_error() {
  # BASH_COMMAND is the unexpanded source text of the failing command (variable
  # names, never their values), so it is safe to put in the alert.
  local line="${BASH_LINENO[0]}" cmd="$BASH_COMMAND"
  if [ "$fallback_posted" -eq 0 ] && [ -x "$SLACK_POST" ]; then
    SLACK_BOT_TOKEN="$SLACK_BOT_TOKEN" SLACK_CHANNEL_ID="$SLACK_CHANNEL_ID" \
      "$SLACK_POST" ":warning: PM run failed before posting a briefing (entrypoint.sh line ${line}: \`${cmd}\`) - check \`fly logs -a circuit-pm\`." || true
  fi
  exit 1
}
trap on_error ERR

mkdir -p "$REPOS_DIR" "$OUT_DIR"
sqlite3 "$DB" < /app/bin/state.sql

# --- 1. Fetch repos -----------------------------------------------------
# Tokens are passed per-command and never persisted: origin stays a tokenless
# URL on the /data volume, so the Claude process (which can read these clones)
# never finds a credential in .git/config, and a rotated PAT can't go stale
# inside a persisted remote URL.
for repo in circuit circuit-prds; do
  dir="${REPOS_DIR}/${repo}"
  case "$repo" in
    circuit)      fetch_token="$GH_TOKEN" ;;                 # PM grooming: Contents read
    circuit-prds) fetch_token="$CIRCUIT_PRDS_WRITE_TOKEN" ;; # also step 6's push credential
  esac
  auth_url="https://x-access-token:${fetch_token}@github.com/Powered-Analysis/${repo}.git"
  if [ -d "$dir/.git" ]; then
    git -C "$dir" fetch --prune "$auth_url" '+refs/heads/main:refs/remotes/origin/main'
    git -C "$dir" checkout main
    git -C "$dir" reset --hard origin/main
  else
    git clone "$auth_url" "$dir"
  fi
  git -C "$dir" remote set-url origin "https://github.com/Powered-Analysis/${repo}.git"
done
cd "${REPOS_DIR}/circuit"

# --- 2. Fresh GitHub views ------------------------------------------------
LAST_BRIEFING_DATE=$(sqlite3 "$DB" "SELECT date FROM briefings ORDER BY date DESC LIMIT 1;")
LAST_BRIEFING_TS=$(sqlite3 "$DB" "SELECT slack_ts FROM briefings ORDER BY date DESC LIMIT 1;")
LAST_BRIEFING_DATE="$LAST_BRIEFING_DATE" GH_REPO="$GH_REPO" OUT_DIR="$OUT_DIR" \
  /app/bin/gather-pm-context.sh

# --- 3. Slack replies since last briefing --------------------------------
SLACK_BOT_TOKEN="${SLACK_BOT_TOKEN:?SLACK_BOT_TOKEN not set}" \
  SLACK_CHANNEL_ID="${SLACK_CHANNEL_ID:?SLACK_CHANNEL_ID not set}" \
  LAST_BRIEFING_TS="$LAST_BRIEFING_TS" OUT_DIR="$OUT_DIR" \
  /app/bin/slack-fetch-replies.sh

# --- 4. SQLite pre-read: dump open decisions/pace/proposals for the prompt
# sqlite3 -json writes nothing at all for an empty result set; normalize that
# to a JSON array so every file the prompt names always parses.
dump_json() {
  sqlite3 -json "$DB" "$1" > "${OUT_DIR}/$2"
  [ -s "${OUT_DIR}/$2" ] || echo '[]' > "${OUT_DIR}/$2"
}
dump_json "SELECT * FROM decisions WHERE status != 'answered';" open-decisions.json
# Every decision id ever issued, answered ones included. open-decisions.json
# hides answered rows, so without this the PM can't tell which D-n ids are
# already taken and a plain INSERT of a "new" decision collides with an old one.
dump_json "SELECT id, status, asked_date, answered_date FROM decisions ORDER BY CAST(substr(id, 3) AS INTEGER);" all-decision-ids.json
dump_json "SELECT * FROM pace ORDER BY date DESC LIMIT 5;" recent-pace.json
dump_json "SELECT * FROM proposals WHERE status = 'proposed';" open-proposals.json
dump_json "SELECT * FROM prd_traceability ORDER BY checked_at DESC;" prd-traceability.json
dump_json "SELECT * FROM prompt_reviews WHERE status != 'landed' ORDER BY file_path;" prompt-review-progress.json
cp /app/bin/state.sql "${OUT_DIR}/ledger-schema.sql"

# --- 5. Run the PM agent (scrubbed env - only auth + repo paths visible) --
# GH_TOKEN inside Claude's own env is PM_GROOMING_TOKEN - the same push-less
# PAT the wrapper used above, scoped to both repos (Issues read/write;
# Contents/Pull requests/Actions read on each; no push to either). Claude's process here reads untrusted external
# content (PR diffs, Slack replies), so the one push-scoped credential on
# this machine (CIRCUIT_PRDS_WRITE_TOKEN) stays out of its env, confined to
# step 1's fetch and step 6's PR push. See docs/team/ops.md.
CLAUDE_CODE_OAUTH_TOKEN="${CLAUDE_CODE_OAUTH_TOKEN:?CLAUDE_CODE_OAUTH_TOKEN not set}" \
  true
# bypassPermissions refuses to run as root, so this specific invocation
# drops to pmuser - it needs write access to its own output dir and
# (in case it stages a PRD edit) the circuit-prds clone, both currently
# root-owned since everything up to here ran as root. Chown, then
# re-authorize root's own git identity on that path for step 6's push,
# since git refuses to operate on a directory it doesn't own without it.
# chown the mktemp parent, not just $OUT_DIR itself - traversal needs +x on
# every path component, and mktemp -d creates that parent 0700 root:root.
# CLAUDE_CODE_DISABLE_BACKGROUND_TASKS pins any subagent to the foreground:
# in -p mode they default to background, and a one-shot run that stops to
# wait for one ends with nothing written (docs/team/ops.md).
chown -R pmuser:pmuser "$(dirname "$OUT_DIR")" "$PRD_REPO_PATH"
runuser -u pmuser -- \
  env -i \
    PATH="$PATH" HOME="/home/pmuser" \
    CLAUDE_CODE_OAUTH_TOKEN="$CLAUDE_CODE_OAUTH_TOKEN" \
    CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 \
    GH_TOKEN="$GH_TOKEN" GH_REPO="$GH_REPO" \
    OUT_DIR="$OUT_DIR" PRD_REPO_PATH="$PRD_REPO_PATH" \
    claude -p --model claude-fable-5 --effort high \
    --disallowedTools "Bash(curl *)" \
    --permission-mode bypassPermissions \
    "You are the product manager. Read docs/team/product-manager.md and \
 docs/team/operating-agreement.md in full and follow them exactly. Context \
 for this run is in \$OUT_DIR/gh-context.json, \$OUT_DIR/slack-replies.json, \
 \$OUT_DIR/open-decisions.json, \$OUT_DIR/all-decision-ids.json (every D-n \
 id ever issued, including answered ones that open-decisions.json omits - a \
 decision you originate takes the next unused number after the highest id \
 listed there; never reuse an id), \$OUT_DIR/recent-pace.json, \
 \$OUT_DIR/open-proposals.json, and \$OUT_DIR/prd-traceability.json \
 (previously recorded conformance results - check here before re-deriving a \
 PRD section's status from scratch), and \$OUT_DIR/prompt-review-progress.json \
 (the reviewer/chat prompts not yet landed - see product-manager.md's \
 Prompt-review scheduling section for how to advance this). \
 \$OUT_DIR/ledger-schema.sql has the exact table/column definitions to \
 target when you write ledger-updates.sql below - read it before writing \
 any SQL. Do the conformance review, groom \
 the issue queue via gh, and stage any PRD edit by editing files directly \
 in \$PRD_REPO_PATH - do NOT run git commands there yourself (no checkout, \
 add, commit, or push); leave it as uncommitted changes in the working \
 tree. A separate privileged step creates the branch, commits, and opens \
 the PR from whatever it finds uncommitted there. Then write exactly \
 three files to \$OUT_DIR: \
 briefing-blocks.json (a Slack Block Kit array per the briefing spec), \
 ledger-updates.sql (SQL statements to apply against the \
 decisions/pace/proposals/prd_traceability/prompt_reviews tables reflecting \
 what you found and decided this run - the file is applied as ONE \
 transaction that is rolled back entirely on the first error, so write \
 idempotent statements (INSERT OR REPLACE, or INSERT ... ON CONFLICT DO \
 UPDATE, for any table with a natural key such as decisions.id or \
 pace.date) and do not include BEGIN/COMMIT yourself), and, only if you staged a PRD edit, prd-pr.json \
 with {title, body}. Do not push or post anything yourself - a separate \
 privileged step handles that."

# Restore root ownership on the persistent volume so next run's step 1
# (which runs as root, before this script chowns anything again) isn't
# the one hitting the dubious-ownership check this time.
chown -R root:root "$PRD_REPO_PATH"

# --- 6. Post-process (privileged: this is what actually touches Slack/git)
# Keep a copy of everything the run produced on the volume first. $OUT_DIR
# lives on the machine's rootfs, which is gone once the machine stops, so
# this is the only place a briefing, ledger file, or PRD PR body can be
# recovered from after a failure further down. Pruned after 14 days.
RUN_DIR="${DATA_DIR}/runs/$(date -u +%Y-%m-%dT%H%M%SZ)"
mkdir -p "$RUN_DIR"
cp -a "${OUT_DIR}/." "$RUN_DIR/"
find "${DATA_DIR}/runs" -mindepth 1 -maxdepth 1 -type d -mtime +14 -exec rm -rf {} +

# Apply the ledger as one transaction, bailing on the first error, so either
# every statement lands or none does. A rejected file must not take the
# briefing post and PRD PR down with it (those are the run's real output, and
# the ledger is only the PM's memory of them), hence the if-condition, which
# the ERR trap ignores. The file is kept on the volume for a human to repair
# and re-apply - see ops/pm-agent/README.md § Volume maintenance.
ledger_failed=""
if [ -f "${OUT_DIR}/ledger-updates.sql" ]; then
  # The extra ';' terminates a final statement the PM left unterminated (an
  # empty statement is a no-op), so COMMIT can't be glued onto it.
  if ! { echo 'BEGIN;'; cat "${OUT_DIR}/ledger-updates.sql"; echo; echo ';'; echo 'COMMIT;'; } \
       | sqlite3 -bail "$DB" 2> "${OUT_DIR}/ledger-error.txt"; then
    ledger_failed="${DATA_DIR}/failed-ledger-updates/$(date -u +%Y-%m-%d).sql"
    mkdir -p "$(dirname "$ledger_failed")"
    cp "${OUT_DIR}/ledger-updates.sql" "$ledger_failed"
    cp "${OUT_DIR}/ledger-error.txt" "$RUN_DIR/ledger-error.txt"
    echo "ledger-updates.sql rejected and not applied (saved to ${ledger_failed}): $(cat "${OUT_DIR}/ledger-error.txt")" >&2
  fi
fi

if [ -f "${OUT_DIR}/prd-pr.json" ]; then
  cd "$PRD_REPO_PATH"
  PRD_PR_TITLE=$(jq -r '.title' "${OUT_DIR}/prd-pr.json")
  jq -r '.body' "${OUT_DIR}/prd-pr.json" > "${OUT_DIR}/prd-pr-body.md"
  # The clone's origin remote is deliberately tokenless (step 1 scrubs it),
  # so the push rides the write-tier PAT passed explicitly here.
  GH_TOKEN="$CIRCUIT_PRDS_WRITE_TOKEN" PRD_PR_TITLE="$PRD_PR_TITLE" PRD_PR_BODY_FILE="${OUT_DIR}/prd-pr-body.md" \
    /app/bin/open-prd-pr.sh
  cd "${REPOS_DIR}/circuit"
fi

if [ -f "${OUT_DIR}/briefing-blocks.json" ]; then
  ts=$(SLACK_BOT_TOKEN="$SLACK_BOT_TOKEN" SLACK_CHANNEL_ID="$SLACK_CHANNEL_ID" \
    "$SLACK_POST" --blocks-file "${OUT_DIR}/briefing-blocks.json")
  today=$(date -u +%Y-%m-%d)
  sqlite3 "$DB" "INSERT OR REPLACE INTO briefings (date, slack_ts, content) VALUES ('${today}', '${ts}', readfile('${OUT_DIR}/briefing-blocks.json'));"
  fallback_posted=1
  if [ -n "$ledger_failed" ]; then
    SLACK_BOT_TOKEN="$SLACK_BOT_TOKEN" SLACK_CHANNEL_ID="$SLACK_CHANNEL_ID" \
      "$SLACK_POST" ":warning: Today's ledger update was rejected by SQLite and not applied - \`$(cat "${OUT_DIR}/ledger-error.txt")\`. The briefing above stands, but the PM's memory of today's decisions/pace/traceability is not recorded until the file saved at \`${ledger_failed}\` on the pm_data volume is repaired and re-applied (ops/pm-agent/README.md § Volume maintenance)." || true
  fi
else
  echo "No briefing-blocks.json produced by the PM run" >&2
  false
fi

echo "PM run complete."
