#!/usr/bin/env bash
# $0 guard for eng-cycle.yml: decide whether to spend a Claude run at all, and if so, on
# which issue. Exits 0 either way; callers read outputs from $GITHUB_OUTPUT.
#
# Requires: gh (authenticated via GH_TOKEN), jq, curl.
# Optional env: SLACK_BOT_TOKEN + SLACK_CHANNEL_ID (dead-man's-switch alert),
#               FORCE_ISSUE (workflow_dispatch override).
set -euo pipefail

REPO="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY not set}"
MILESTONE="Public beta - Sept 16"
OUT="${GITHUB_OUTPUT:?GITHUB_OUTPUT not set}"

emit() { echo "$1=$2" >> "$OUT"; }

# --- One-open-PR brake -------------------------------------------------
open_count=$(gh pr list --repo "$REPO" --state open --json headRefName \
  --jq '[.[] | select(.headRefName | startswith("claude/"))] | length')
if [ "$open_count" -gt 0 ]; then
  echo "An open claude/* PR already exists - nothing to do this run."
  emit should_run false
  exit 0
fi

# --- PM dead-man's-switch: alert if today's briefing hasn't posted -----
# Filters on OUR bot's own Slack identity (resolved live via auth.test), not
# "any bot" - the team's Slack app is a single shared identity across GHA
# alerts and the PM today, but this keeps the check correct if another bot
# or app is ever invited into the channel.
if [ -n "${SLACK_BOT_TOKEN:-}" ] && [ -n "${SLACK_CHANNEL_ID:-}" ]; then
  today_start_epoch=$(date -u -d 'today 00:00:00' +%s 2>/dev/null || date -u -v0H -v0M -v0S +%s)
  our_bot_id=$(curl -sS -H "Authorization: Bearer ${SLACK_BOT_TOKEN}" \
    "https://slack.com/api/auth.test" | jq -r '.bot_id // empty')
  today_msgs=$(curl -sS -H "Authorization: Bearer ${SLACK_BOT_TOKEN}" \
    "https://slack.com/api/conversations.history?channel=${SLACK_CHANNEL_ID}&oldest=${today_start_epoch}" \
    | jq --arg bot_id "$our_bot_id" '[.messages[]? | select($bot_id != "" and .bot_id == $bot_id)] | length')
  if [ "${today_msgs:-0}" = "0" ]; then
    scripts/team/slack-post.sh ":rotating_light: No PM briefing has posted today - the circuit-pm Fly machine may not have woken up. Check fly logs -a circuit-pm." || true
  fi
fi

# --- Pick the next issue -------------------------------------------------
if [ -n "${FORCE_ISSUE:-}" ]; then
  emit should_run true
  emit issue_number "$FORCE_ISSUE"
  exit 0
fi

# Candidates: open issues in the launch milestone labeled 'cycle', excluding
# 'blocked' and 'needs-nicky'. Prefer one already 'in-progress' (crash
# recovery), else the lowest-numbered remaining C## in the title.
candidates=$(gh issue list --repo "$REPO" --milestone "$MILESTONE" --label cycle \
  --state open --json number,title,labels --limit 200 \
  --jq '[.[] | select((.labels | map(.name) | any(. == "blocked" or . == "needs-nicky")) | not)]')

in_progress=$(echo "$candidates" | jq '[.[] | select(.labels | map(.name) | any(. == "in-progress"))] | sort_by(.number) | first')

if [ "$in_progress" != "null" ]; then
  chosen="$in_progress"
else
  chosen=$(echo "$candidates" | jq 'sort_by(.number) | first')
fi

if [ "$chosen" = "null" ] || [ -z "$chosen" ]; then
  echo "No unblocked cycle issue available - nothing to do this run."
  emit should_run false
  exit 0
fi

issue_number=$(echo "$chosen" | jq -r '.number')
emit should_run true
emit issue_number "$issue_number"
