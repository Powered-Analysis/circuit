#!/usr/bin/env bash
# Post deferred issue writes produced by a cycle agent whose token is
# read-only on the issue surface (CIRCUIT_AUTHOR_TOKEN). The agent writes
# team-output/escalation.json during its run; this wrapper step applies it
# afterward with an issues:write credential (CIRCUIT_REVISER_TOKEN). Same
# deferred-output pattern as the PM's Fly entrypoint (briefing-blocks.json,
# prd-pr.json): the agent proposes, a deterministic privileged step disposes.
#
# File format - a single action object, or an array of at most 3:
#   {"issue": 12, "comment": "...", "add_labels": ["needs-nicky"]}
#   {"new_issue": {"title": "...", "body": "...", "labels": ["needs-nicky"]}}
#
# Requires: gh (authenticated via GH_TOKEN with issues:write), jq.
set -euo pipefail

FILE="${1:-team-output/escalation.json}"
REPO="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY not set}"

if [ ! -f "$FILE" ]; then
  echo "post-issue-output.sh: no $FILE - nothing to post."
  exit 0
fi

actions=$(jq 'if type == "array" then . else [.] end | .[:3]' "$FILE")
count=$(echo "$actions" | jq 'length')
echo "Applying $count deferred issue write(s) from $FILE"

echo "$actions" | jq -c '.[]' | while IFS= read -r action; do
  if [ "$(echo "$action" | jq 'has("new_issue")')" = "true" ]; then
    title=$(echo "$action" | jq -r '.new_issue.title // empty')
    if [ -z "$title" ]; then echo "skipping new_issue with no title" >&2; continue; fi
    body=$(echo "$action" | jq -r '.new_issue.body // ""')
    label_args=()
    while IFS= read -r l; do [ -n "$l" ] && label_args+=(--label "$l"); done \
      < <(echo "$action" | jq -r '.new_issue.labels // [] | .[]')
    gh issue create --repo "$REPO" --title "$title" --body "$body" "${label_args[@]}"
  else
    number=$(echo "$action" | jq -r '.issue // empty')
    if [ -z "$number" ]; then echo "skipping action with no issue number" >&2; continue; fi
    comment=$(echo "$action" | jq -r '.comment // empty')
    if [ -n "$comment" ]; then
      gh issue comment "$number" --repo "$REPO" --body "$comment"
    fi
    label_args=()
    while IFS= read -r l; do [ -n "$l" ] && label_args+=(--add-label "$l"); done \
      < <(echo "$action" | jq -r '.add_labels // [] | .[]')
    if [ "${#label_args[@]}" -gt 0 ]; then
      gh issue edit "$number" --repo "$REPO" "${label_args[@]}"
    fi
  fi
done
