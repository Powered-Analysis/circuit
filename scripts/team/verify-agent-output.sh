#!/usr/bin/env bash
# Post-run outcome verification for the Claude agent workflows (eng-cycle,
# eng-revise, adv-tests, triage).
#
# THE GAP THIS CLOSES: the `anthropics/claude-code-action@v1` step exits 0
# whenever the agent *process* finishes, regardless of whether it produced
# the artifact it was asked for - a PR, a pushed revision, an issue comment,
# or a deferred escalation. A "green but empty" run is therefore
# indistinguishable from a productive one: no PR appears, the failure-alert
# step never fires (it only runs on failure()), and a cycle issue that the
# workflow already claimed sits stranded in `in-progress` forever with
# nothing to show. This actually happened to issue #88.
#
# This script runs `if: always()` after the agent step and makes the run's
# real outcome observable. It decides, per workflow MODE, whether the
# expected output materialized, appends one line to a durable "agent run
# log" tracking issue (found or created by the `agent-log` label), and on a
# silent no-op raises a Slack alert and un-strands the claimed issue (drops
# `in-progress`, adds `needs-nicky`) so the guard won't quietly re-pick and
# re-burn it. A no-op does NOT fail the run - the tracking issue and the
# alert are the state surface; a red X here would only double-fire the
# separate failure-alert step and blur infra failures against agent no-ops.
#
# Runs on the reviser-tier credential (issues:write + pull-requests:read,
# CIRCUIT_REVISER_TOKEN), never the agent's own read-only author token -
# same "privileged deterministic step disposes what the agent proposes"
# pattern as post-issue-output.sh.
#
# Required env:
#   MODE                cycle | advtest | revise | triage
#   GH_TOKEN            issues:write + pull-requests:read (CIRCUIT_REVISER_TOKEN)
#   GITHUB_REPOSITORY   owner/repo
#   GITHUB_SERVER_URL   e.g. https://github.com
#   GITHUB_RUN_ID       for the run permalink
# Optional env:
#   SLACK_BOT_TOKEN, SLACK_CHANNEL_ID   anomaly alert (skipped if unset)
#   AGENT_RAN           when not "true" the agent step didn't run (guard
#                       skipped the spend); this script no-ops silently.
# Mode-specific env:
#   cycle:   ISSUE_NUMBER
#   advtest: (none beyond common)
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

# The agent step never ran (guard chose not to spend) - there is no outcome
# to verify or record. Stay silent so the run log reflects only real work.
if [ "${AGENT_RAN:-}" != "true" ]; then
  echo "verify-agent-output.sh: AGENT_RAN != true - agent did not run, nothing to verify."
  exit 0
fi

# --- Durable run log -----------------------------------------------------
# A single open issue carrying the `agent-log` label. Every run appends one
# comment; the label makes it findable without storing an id anywhere. It
# holds no `cycle` label and isn't in the launch milestone, so the eng-cycle
# guard never selects it, and bot-authored comments/edits never re-trigger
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
          --body $'Append-only outcome trail for the Claude agent workflows (eng-cycle, eng-revise, adv-tests, triage).\n\nEach comment below is one run: its workflow, the outcome, and a link. Maintained automatically by `scripts/team/verify-agent-output.sh` — please leave this issue open.' \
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
      # Housekeeping: a merged PR closes the issue but the claim label lingers
      # (the #21 stale-label gap). Drop it on the success path too.
      gh issue edit "$ISSUE_NUMBER" --repo "$REPO" --remove-label in-progress >/dev/null 2>&1 || true
    else
      NOOP=true
      DETAIL="no PR, no escalation — issue #$ISSUE_NUMBER left claimed with nothing produced"
      # Un-strand: drop the claim and flag for Nicky so the guard won't
      # silently re-pick it next run and burn the same spend again.
      gh issue edit "$ISSUE_NUMBER" --repo "$REPO" \
        --remove-label in-progress --add-label needs-nicky >/dev/null 2>&1 \
        && REMEDIATION=" Relabeled #$ISSUE_NUMBER needs-nicky (dropped in-progress)." \
        || REMEDIATION=" (could not relabel #$ISSUE_NUMBER)"
    fi
    LABEL="issue #$ISSUE_NUMBER"
    WF="eng-cycle"
    ;;

  advtest)
    # Same brake logic on the advtest/* prefix; adv-tests claims no issue, so
    # a no-op is alert + log only.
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
    # A revision responds either with pushed commits (head SHA moves) or with
    # posted comments/reviews ("answer every comment with a stated reason").
    # No-op only when neither changed.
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
    # also open a claude/* PR. No-op when the issue gained no comment and no
    # claude/* PR references it.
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
      gh issue edit "$ISSUE_NUMBER" --repo "$REPO" --add-label needs-nicky >/dev/null 2>&1 \
        && REMEDIATION=" Flagged #$ISSUE_NUMBER needs-nicky." \
        || REMEDIATION=" (could not flag #$ISSUE_NUMBER)"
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
  log_run "🚫 **$WF**$context · green but no output — $DETAIL.$REMEDIATION · [run]($RUN_URL) · $NOW"
  alert ":warning: *$WF* ran green but produced no output$context — $DETAIL.$REMEDIATION See $RUN_URL"
  echo "verify-agent-output.sh: NO-OP detected for $WF$context"
else
  log_run "✅ **$WF**$context · $DETAIL · [run]($RUN_URL) · $NOW"
  echo "verify-agent-output.sh: OK - $WF$context ($DETAIL)"
fi
