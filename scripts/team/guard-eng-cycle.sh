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
# Only checks after ~11:00 UTC (past the PM's ~10:00 UTC wake time plus an
# hour of buffer) - this guard also runs on every merge event, any time of
# day, and a merge at say 1am ET is hours before the PM has even had its
# daily chance to run yet. Without this, every early merge fired a false
# "PM didn't post" alarm before the PM's window had even opened.
if [ -n "${SLACK_BOT_TOKEN:-}" ] && [ -n "${SLACK_CHANNEL_ID:-}" ] && [ "$(date -u +%H)" -ge 11 ]; then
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
# 'blocked', `post-launch`, and 'needs-nicky'. Prefer one already 'in-progress' 
# (crash recovery, and exempt from the dependency check below - if it was 
# eligible enough to start, it's eligible enough to finish). Otherwise prefer 
# one labeled 'priority-now' (the PM's lever to queue-jump a newly-filed issue
# ahead of the pre-seeded backlog), else the lowest-numbered remaining
# dependency-satisfied issue.
candidates=$(gh issue list --repo "$REPO" --milestone "$MILESTONE" --label cycle \
  --state open --json number,title,body,labels --limit 200 \
  --jq '[.[] | select((.labels | map(.name) | any(. == "blocked" or . == "needs-nicky" or . == "post-launch")) | not)]')

in_progress=$(echo "$candidates" | jq '[.[] | select(.labels | map(.name) | any(. == "in-progress"))] | sort_by(.number) | first')

if [ "$in_progress" != "null" ]; then
  chosen="$in_progress"
else
  # Dependency check: an issue naming "Depends on: #N[, #M...]" in its body
  # is only eligible once every referenced issue is closed. Checked here
  # rather than relying solely on manual 'blocked' labeling, since the PM's
  # daily grooming pass can lag behind a same-day merge or dispatch.
  # NUL/newline-safe iteration: `for row in $(jq -c '.[]')` word-splits on
  # every space inside the JSON (titles and bodies are full of them),
  # shredding each object into invalid fragments. `while read` over a
  # process substitution reads one compact-JSON line per object intact,
  # and (unlike a trailing pipe into `while read`) keeps `ready`'s updates
  # in this shell instead of a subshell that discards them on loop exit.
  ready="[]"
  while IFS= read -r row; do
    [ -z "$row" ] && continue
    body=$(echo "$row" | jq -r '.body // ""')
    deps=$(echo "$body" | grep -oE 'Depends on:[^.\n]*' | grep -oE '#[0-9]+' | tr -d '#' || true)
    unmet=false
    for dep in $deps; do
      dep_state=$(gh issue view "$dep" --repo "$REPO" --json state --jq '.state' 2>/dev/null || echo "OPEN")
      if [ "$dep_state" != "CLOSED" ]; then
        unmet=true
        break
      fi
    done
    if [ "$unmet" = "false" ]; then
      ready=$(echo "$ready" | jq --argjson r "$row" '. + [$r]')
    fi
  done < <(echo "$candidates" | jq -c '.[]')

  priority_now=$(echo "$ready" | jq '[.[] | select(.labels | map(.name) | any(. == "priority-now"))] | sort_by(.number) | first')
  if [ "$priority_now" != "null" ]; then
    chosen="$priority_now"
  else
    chosen=$(echo "$ready" | jq 'sort_by(.number) | first')
  fi
fi

if [ "$chosen" = "null" ] || [ -z "$chosen" ]; then
  echo "No unblocked cycle issue available - nothing to do this run."
  emit should_run false
  exit 0
fi

issue_number=$(echo "$chosen" | jq -r '.number')
emit should_run true
emit issue_number "$issue_number"
