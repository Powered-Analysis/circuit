#!/usr/bin/env bash
# Gather fresh GitHub views for the PM's run and write them to
# team-output/gh-context.json. Read-only against GitHub - never mutates
# anything. Run from /data/repos/circuit.
#
# Requires: gh (authenticated via GH_TOKEN), jq.
# Env: LAST_BRIEFING_DATE (from state.sqlite; empty on first-ever run).
set -euo pipefail

REPO="${GH_REPO:?set GH_REPO=Powered-Analysis/circuit}"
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

jq -n \
  --argjson merged_prs "$merged_prs" \
  --argjson merged_diffs "$merged_diffs" \
  --argjson open_prs "$open_prs" \
  --argjson issue_queue "$issue_queue" \
  --argjson workflow_failures "$workflow_failures" \
  '{merged_prs: $merged_prs, merged_diffs: $merged_diffs, open_prs: $open_prs, issue_queue: $issue_queue, workflow_failures: $workflow_failures}' \
  > "${OUT_DIR}/gh-context.json"

echo "Wrote ${OUT_DIR}/gh-context.json"
