#!/usr/bin/env bash
# Post-run outcome verification for the Claude agent workflows (eng-cycle,
# eng-revise, adv-tests, triage).
#
# THE GAP THIS CLOSES: claude-code-action exits 0 whenever the agent process
# finishes, regardless of whether it produced its expected artifact - a PR, a
# pushed revision, an issue comment, or a deferred escalation. A "green but
# empty" run was therefore invisible: no PR appeared, the failure-alert step
# never fired (it only runs on failure()), and a claimed cycle issue sat
# stranded in-progress forever (e.g. #88). Nothing asserted the output existed.
#
# This runs after a *successful* agent step and makes the run's real outcome
# observable. Per MODE it decides whether the expected output materialized,
# appends one line to a durable "agent run log" tracking issue (found/created
# by the `agent-log` label), and on a no-op raises a Slack alert and drops the
# claimed issue's in-progress label so it isn't stranded and re-picked.
#
# It deliberately does NOT reconstruct *why* the agent did nothing: the agent
# steps set `display_report: true`, so the agent's own report is in the run's
# GitHub Step Summary - the true source. The alert and log link there rather
# than parsing a copy.
#
# Runs on the reviser-tier credential (issues:write + pull-requests:read,
# CIRCUIT_REVISER_TOKEN), never the agent's read-only author token - same
# "privileged deterministic step disposes what the agent proposes" pattern as
# post-issue-output.sh.
#
# Required env:
#   MODE                cycle | advtest | revise | triage
#   GH_TOKEN            issues:write + pull-requests:read
#   GITHUB_REPOSITORY   owner/repo
#   GITHUB_SERVER_URL   e.g. https://github.com
#   GITHUB_RUN_ID       for the run permalink
# Optional env:
#   SLACK_BOT_TOKEN, SLACK_CHANNEL_ID   anomaly alert (skipped if unset)
#   AGENT_RAN           when not "true", the agent step didn't run; no-op silently.
# Mode-specific env:
#   cycle:   ISSUE_NUMBER
#   advtest: (none)
#   revise:  PR_NUMBER  HEAD_SHA_BEFORE  ACTIVITY_BEFORE
#   triage:  ISSUE_NUMBER  ACTIVITY_BEFORE
#
# Requires: gh (authenticated via GH_TOKEN), jq.
set -euo pipefail

REPO="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY not set}"
MODE="${MODE:?MODE not set (cycle|advtest|revise|triage)}"
RUN_URL="${GITHUB_SERVER_URL:-https://github.com}/${REPO}/actions/runs/${GITHUB_RUN_ID:-0}"
NOW="$(date -u +'%Y-%m-%dT%H:%M:%SZ')"
TRACK_LABEL="agent-log"

# The agent step never ran (guard chose not to spend) - nothing to verify.
if [ "${AGENT_RAN:-}" != "true" ]; then
  echo "verify-agent-output.sh: AGENT_RAN != true - agent did not run, nothing to verify."
  exit 0
fi

# --- Durable run log -----------------------------------------------------
# A single open issue carrying the `agent-log` label; every run appends one
# comment. The label makes it findable without storing an id anywhere. It
# holds no `cycle` label and isn't in the launch milestone, so the eng-cycle
# guard never selects it, and bot-authored comments never re-trigger
# eng-revise (those triggers require nickybell as the actor).
find_or_create_tracking_issue() {
  gh label create "$TRACK_LABEL" --repo "$REPO" --color ededed \
    --description "Circuit agent run log (append-only outcome trail)" >/dev/null 2>&1 || true
  local n
  n=$(gh issue list --repo "$REPO" --label "$TRACK_LABEL" --state open --limit 5 \
        --json number --jq '.[0].number // empty')
  if [ -z "$n" ]; then
    n=$(gh issue create --repo "$REPO" --label "$TRACK_LABEL" \
          --title "Agent run log" \
          --body $'Append-only outcome trail for the Claude agent workflows (eng-cycle, eng-revise, adv-tests, triage).\n\nEach comment is one run: its workflow, the outcome, and a link. Why the agent did what it did is in that run\'s GitHub Step Summary. Maintained automatically by `scripts/team/verify-agent-output.sh` — please leave open.' \
        | grep -oE '[0-9]+$')
  fi
  echo "$n"
}

log_run() { # $1 = markdown line
  local track
  track=$(find_or_create_tracking_issue)
  gh issue comment "$track" --repo "$REPO" --body "$1" >/dev/null
  echo "verify-agent-output.sh: logged to agent-log issue #$track"
}

alert() { # $1 = message
  if [ -n "${SLACK_BOT_TOKEN:-}" ] && [ -n "${SLACK_CHANNEL_ID:-}" ]; then
    scripts/team/slack-post.sh "$1" || true
  fi
}

ESCALATION_FILE="team-output/escalation.json"
escalated() { [ -f "$ESCALATION_FILE" ]; }

open_pr_on_prefix() { # $1 = branch prefix
  gh pr list --repo "$REPO" --state open --json headRefName \
    --jq "[.[] | select(.headRefName | startswith(\"$1\"))] | length"
}

# NOOP=true means the agent produced nothing; DETAIL is human-readable.
NOOP=false
DETAIL=""
REMEDIATION=""

case "$MODE" in
  cycle)
    # The guard's one-open-PR brake guarantees no open claude/* PR existed at
    # run start, so any open claude/* PR now is this run's work. A PR opened
    # AND merged within the run leaves no open PR but closes the issue, so a
    # now-CLOSED claimed issue also counts as output (the #21/#99 case).
    ISSUE_NUMBER="${ISSUE_NUMBER:?cycle mode requires ISSUE_NUMBER}"
    issue_state=$(gh issue view "$ISSUE_NUMBER" --repo "$REPO" --json state --jq '.state' 2>/dev/null || echo UNKNOWN)
    if [ "$(open_pr_on_prefix 'claude/')" -gt 0 ]; then
      DETAIL="opened a claude/* PR"
    elif escalated; then
      DETAIL="wrote an escalation (see the deferred-writes step)"
    elif [ "$issue_state" = "CLOSED" ]; then
      DETAIL="PR opened and already merged (issue #$ISSUE_NUMBER is closed)"
      # Housekeeping: a merged PR closes the issue but the claim label lingers.
      gh issue edit "$ISSUE_NUMBER" --repo "$REPO" --remove-label in-progress >/dev/null 2>&1 || true
    else
      NOOP=true
      DETAIL="no PR, no escalation"
      # Un-strand: drop the claim so the guard won't silently re-pick it.
      gh issue edit "$ISSUE_NUMBER" --repo "$REPO" --remove-label in-progress >/dev/null 2>&1 \
        && REMEDIATION=" Dropped in-progress on #$ISSUE_NUMBER." \
        || REMEDIATION=" (could not drop in-progress on #$ISSUE_NUMBER)"
    fi
    LABEL="issue #$ISSUE_NUMBER"
    WF="eng-cycle"
    ;;

  advtest)
    if [ "$(open_pr_on_prefix 'advtest/')" -gt 0 ]; then
      DETAIL="opened an advtest/* PR"
    elif escalated; then
      DETAIL="wrote an escalation (see the deferred-writes step)"
    else
      NOOP=true
      DETAIL="no advtest/* PR and no escalation"
    fi
    LABEL=""
    WF="adv-tests"
    ;;

  revise)
    # A revision responds with pushed commits (head SHA moves) or a posted
    # reply. No-op only when neither changed.
    PR_NUMBER="${PR_NUMBER:?revise mode requires PR_NUMBER}"
    pr_json=$(gh pr view "$PR_NUMBER" --repo "$REPO" --json headRefOid,comments,reviews 2>/dev/null || echo '{}')
    head_now=$(echo "$pr_json" | jq -r '.headRefOid // ""')
    activity_now=$(echo "$pr_json" | jq -r '((.comments|length) + (.reviews|length)) // 0')
    if [ -n "$head_now" ] && [ "$head_now" != "${HEAD_SHA_BEFORE:-}" ]; then
      DETAIL="pushed new commits to PR #$PR_NUMBER"
    elif [ "${activity_now:-0}" -gt "${ACTIVITY_BEFORE:-0}" ]; then
      DETAIL="replied on PR #$PR_NUMBER without a code change"
    else
      NOOP=true
      DETAIL="no new commits and no reply on PR #$PR_NUMBER"
    fi
    LABEL="PR #$PR_NUMBER"
    WF="eng-revise"
    ;;

  triage)
    # A standalone-issue response must end by commenting on the issue, and may
    # also open a claude/* PR. No-op when neither happened.
    ISSUE_NUMBER="${ISSUE_NUMBER:?triage mode requires ISSUE_NUMBER}"
    activity_now=$(gh issue view "$ISSUE_NUMBER" --repo "$REPO" --json comments --jq '.comments|length' 2>/dev/null || echo 0)
    linked_pr=$(gh pr list --repo "$REPO" --state all --search "#$ISSUE_NUMBER in:body" --json headRefName \
                  --jq "[.[] | select(.headRefName | startswith(\"claude/\"))] | length" 2>/dev/null || echo 0)
    if [ "${activity_now:-0}" -gt "${ACTIVITY_BEFORE:-0}" ]; then
      DETAIL="responded on issue #$ISSUE_NUMBER"
    elif [ "${linked_pr:-0}" -gt 0 ]; then
      DETAIL="opened a claude/* PR for issue #$ISSUE_NUMBER"
    else
      NOOP=true
      DETAIL="no comment and no PR for issue #$ISSUE_NUMBER"
    fi
    LABEL="issue #$ISSUE_NUMBER"
    WF="triage"
    ;;

  *)
    echo "verify-agent-output.sh: unknown MODE '$MODE'" >&2
    exit 1
    ;;
esac

context=""
[ -n "$LABEL" ] && context=" · $LABEL"

if [ "$NOOP" = "true" ]; then
  log_run "🚫 **$WF**$context · green but no output — $DETAIL.$REMEDIATION Why: see the run's Step Summary. · [run]($RUN_URL) · $NOW"
  alert ":warning: *$WF* ran green but produced no output$context — $DETAIL.$REMEDIATION Why: see the run's Step Summary → $RUN_URL"
  echo "verify-agent-output.sh: NO-OP detected for $WF$context"
else
  log_run "✅ **$WF**$context · $DETAIL · [run]($RUN_URL) · $NOW"
  echo "verify-agent-output.sh: OK - $WF$context ($DETAIL)"
fi
