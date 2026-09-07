#!/usr/bin/env bash
# Gather fresh GitHub views for the PM's run and write them to
# team-output/gh-context.json. Read-only against GitHub - never mutates
# anything. Reads circuit (PRs/issues/workflow runs) and circuit-prds (open
# PRD PRs + their conversations); GH_TOKEN=PM_GROOMING_TOKEN now spans both.
#
# Requires: gh (authenticated via GH_TOKEN), jq.
# Env: LAST_BRIEFING_DATE (from state.sqlite; empty on first-ever run).
set -euo pipefail

REPO="${GH_REPO:?set GH_REPO=Powered-Analysis/circuit}"
# The PM's own home repo. GH_TOKEN (PM_GROOMING_TOKEN) now carries read access
# here too, so we can pull PRD PR conversations that the pinned submodule can't
# surface (it only exposes files at the pinned SHA, never PR threads).
PRDS_REPO="${GH_PRDS_REPO:-Powered-Analysis/circuit-prds}"
OUT_DIR="${OUT_DIR:?set OUT_DIR to the team-output directory}"
SINCE="${LAST_BRIEFING_DATE:-1970-01-01}"
mkdir -p "$OUT_DIR"

merged_prs=$(gh pr list --repo "$REPO" --state merged --search "merged:>=${SINCE}" \
  --json number,title,url,mergedAt,author --limit 50)

# Cap each diff so a large PR doesn't blow the prompt budget - the PM reads
# interfaces/structure for conformance checking, not a full line-by-line diff.
merged_diffs="[]"
for num in $(echo "$merged_prs" | jq -r '.[].number'); do
  diff=$(gh pr diff "$num" --repo "$REPO" 2>/dev/null | head -c 20000 || echo "")
  merged_diffs=$(echo "$merged_diffs" | jq --arg n "$num" --arg d "$diff" '. + [{number: ($n|tonumber), diff: $d}]')
done

open_prs=$(gh pr list --repo "$REPO" --state open \
  --json number,title,url,createdAt,isDraft,headRefName,reviewDecision,latestReviews --limit 20)

issue_queue=$(gh issue list --repo "$REPO" --milestone "Public beta - Sept 16" --state open \
  --json number,title,body,labels,createdAt --limit 100)

workflow_failures=$(gh run list --repo "$REPO" --status failure --limit 15 \
  --json databaseId,name,createdAt,url)

# Open PRD PRs on circuit-prds and their conversations. This is the visibility
# the submodule knit can't give: the daily PM sees review state and the actual
# comment/review threads on its own pm/* proposals (and any of Nicky's), so it
# can factor pending PRD discussion into the briefing instead of learning about
# it only when pm-revise.yml is later triggered by an event.
prds_open_prs=$(gh pr list --repo "$PRDS_REPO" --state open \
  --json number,title,url,createdAt,isDraft,headRefName,reviewDecision,latestReviews --limit 20)

prds_pr_threads="[]"
for num in $(echo "$prds_open_prs" | jq -r '.[].number'); do
  # comments = issue-level conversation; reviews = review bodies + verdicts.
  threads=$(gh pr view "$num" --repo "$PRDS_REPO" \
    --json number,comments,reviews 2>/dev/null || echo '{}')
  prds_pr_threads=$(echo "$prds_pr_threads" | jq --argjson t "$threads" '. + [$t]')
done

# Assemble the final context object. The big blobs are handed to jq through
# files (--slurpfile), never --argjson: on Linux a single argv element is capped
# at 128 KiB (MAX_ARG_STRLEN), independent of overall ARG_MAX, so passing a large
# value on the command line fails exec() with "Argument list too long".
# merged_diffs alone can reach ~1 MB (up to 50 PRs x 20 KB diff each), and
# issue_queue (100 issue bodies) can also clear the cap. --slurpfile reads a
# file's JSON stream into an array; each file holds exactly one value, so we take
# $name[0].
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
printf '%s' "$merged_prs"        > "$work/merged_prs.json"
printf '%s' "$merged_diffs"      > "$work/merged_diffs.json"
printf '%s' "$open_prs"          > "$work/open_prs.json"
printf '%s' "$issue_queue"       > "$work/issue_queue.json"
printf '%s' "$workflow_failures" > "$work/workflow_failures.json"
printf '%s' "$prds_open_prs"     > "$work/prds_open_prs.json"
printf '%s' "$prds_pr_threads"   > "$work/prds_pr_threads.json"

jq -n \
  --slurpfile merged_prs "$work/merged_prs.json" \
  --slurpfile merged_diffs "$work/merged_diffs.json" \
  --slurpfile open_prs "$work/open_prs.json" \
  --slurpfile issue_queue "$work/issue_queue.json" \
  --slurpfile workflow_failures "$work/workflow_failures.json" \
  --slurpfile prds_open_prs "$work/prds_open_prs.json" \
  --slurpfile prds_pr_threads "$work/prds_pr_threads.json" \
  '{merged_prs: $merged_prs[0], merged_diffs: $merged_diffs[0], open_prs: $open_prs[0], issue_queue: $issue_queue[0], workflow_failures: $workflow_failures[0], prds_open_prs: $prds_open_prs[0], prds_pr_threads: $prds_pr_threads[0]}' \
  > "${OUT_DIR}/gh-context.json"

echo "Wrote ${OUT_DIR}/gh-context.json"
