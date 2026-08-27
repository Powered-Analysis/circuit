#!/usr/bin/env bash
# Open a PR in circuit-prds from a PRD edit the PM staged during its run.
# Never pushes to circuit-prds main - only ever opens a PR against it, per
# the operating agreement. Run from /data/repos/circuit-prds after Claude has
# already made the edit(s) and left the working tree dirty.
#
# Requires: git, gh (authenticated via a token with push access to
# circuit-prds - SUBMODULE_SYNC_TOKEN). Env: PRD_PR_TITLE, PRD_PR_BODY_FILE.
set -euo pipefail

REPO="Powered-Analysis/circuit-prds"
TITLE="${PRD_PR_TITLE:?set PRD_PR_TITLE}"
BODY_FILE="${PRD_PR_BODY_FILE:?set PRD_PR_BODY_FILE}"
DATE_SLUG=$(date -u +%Y-%m-%d)

if git diff --quiet && git diff --cached --quiet; then
  echo "open-prd-pr.sh: no staged PRD changes - nothing to open a PR for."
  exit 0
fi

slug=$(echo "$TITLE" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-' | sed 's/^-\|-$//g' | cut -c1-40)
branch="pm/${DATE_SLUG}-${slug}"

git checkout -b "$branch"
git add -A
git -c user.name="circuit-pm[bot]" -c user.email="circuit-pm@users.noreply.github.com" \
  commit -m "docs: ${TITLE}"
git push -u origin "$branch"

gh pr create --repo "$REPO" --base main --head "$branch" --title "$TITLE" --body-file "$BODY_FILE"

echo "Opened PRD PR from ${branch}"
