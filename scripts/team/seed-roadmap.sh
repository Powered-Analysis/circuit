#!/usr/bin/env bash
# One-time seed for the "Public beta - Sept 16" milestone: labels, the C01-C18
# cycle issues, the conformance-audit issue, and the post-launch backlog issue.
#
# NOT run automatically by any workflow - run once by hand (or by the bootstrap
# agent) after the repo and labels are otherwise ready:
#   GH_TOKEN=... scripts/team/seed-roadmap.sh
#
# Idempotency: re-running skips a milestone/label/issue that already exists by
# title, so it's safe to re-run after a partial failure, but it will NOT update
# an issue that was already created and then edited by hand.
set -euo pipefail

REPO="${GH_REPO:?set GH_REPO=Powered-Analysis/circuit}"
MILESTONE_TITLE="Public beta - Sept 16"
MILESTONE_DUE="2026-09-16T00:00:00Z"

echo "==> Milestone"
existing_milestone=$(gh api "repos/${REPO}/milestones?state=all" --jq ".[] | select(.title == \"${MILESTONE_TITLE}\") | .number" || true)
if [ -n "$existing_milestone" ]; then
  echo "Milestone already exists (#${existing_milestone})"
else
  gh api "repos/${REPO}/milestones" -f title="$MILESTONE_TITLE" -f due_on="$MILESTONE_DUE" >/dev/null
  echo "Created milestone: $MILESTONE_TITLE"
fi

echo "==> Labels"
declare -A LABELS=(
  [cycle]="1d76db:A groomed, ready-to-work issue sized for one PR"
  [in-progress]="fbca04:An engineer has claimed this issue and has a branch open"
  [blocked]="b60205:Cannot proceed - waiting on a dependency"
  [needs-nicky]="d93f0b:A decision only Nicky can make is blocking progress"
  [conformance]="5319e7:Merged code drifted from its governing PRD, or vice versa"
  [proposal]="0e8a16:A hire or scope change proposed via the daily briefing"
  [post-launch]="c5def5:Scoped work explicitly deferred past Sept 16"
  [tests]="bfd4f2:A test-only PR from the SDET"
  [priority-now]="e99695:Applied by the PM to force the guard to pick this issue next, ahead of the default lowest-unblocked-number order"
)
for name in "${!LABELS[@]}"; do
  color="${LABELS[$name]%%:*}"
  desc="${LABELS[$name]#*:}"
  if gh label list --repo "$REPO" --json name --jq '.[].name' | grep -qx "$name"; then
    echo "Label '$name' already exists"
  else
    gh label create "$name" --repo "$REPO" --color "$color" --description "$desc"
  fi
done

create_issue() {
  # create_issue <title> <labels-csv> <body>  ->  echoes the issue number
  local title="$1" labels="$2" body="$3"
  local num
  num=$(gh issue list --repo "$REPO" --state all --search "in:title \"${title}\"" --json number,title \
    --jq ".[] | select(.title == \"${title}\") | .number" || true)
  if [ -n "$num" ]; then
    echo "Issue already exists: ${title} (#${num})" >&2
    echo "$num"
    return
  fi
  num=$(gh issue create --repo "$REPO" --title "$title" --label "$labels" \
    --milestone "$MILESTONE_TITLE" --body "$body" | grep -oE '[0-9]+$')
  echo "Created: ${title} (#${num})" >&2
  echo "$num"
}

echo "==> Cycle issues"

C01=$(create_issue "C01: CI + test scaffolding" "cycle" "$(cat <<'EOF'
Land `backend-tests.yml` (pytest CI on every PR) and pytest config/conftest -
zero test content in this PR. Close PR #8 with credit and an explanation: it's
Claude-co-authored, which makes it non-adoptable under the no-agent-authored-
tests rule (see docs/team/operating-agreement.md). The SDET's first nights
backfill the foundational suite from spec independently.

PRD: N/A (infra). Depends on: none.
EOF
)")

C02=$(create_issue "C02: Deploy skeleton" "cycle,blocked" "$(cat <<EOF
Dockerfile (uv-based, \`ARG GIT_SHA\` threaded into \`app/version.py\`),
fly.toml for a staging app, and a \`deploy.yml\` workflow.

Depends on: #${C01}. Blocked on **D-1** (Nicky): Fly org + Supabase project +
secrets, ~20 min.
EOF
)")

C03=$(create_issue "C03: PRD 1 auth" "cycle,blocked" "$(cat <<EOF
Supabase JWT verification on both SSE streams, an \`authorized_users\` check,
a denylist, and a dev-bypass for local work.

PRD: PRD 1. Depends on: #${C02}. Blocked on **D-2** (Nicky): Supabase Auth
configuration.
EOF
)")

C04=$(create_issue "C04: PRD 8 rate limiting" "cycle" "$(cat <<EOF
Atomic check-and-increment against the existing \`rate_limits\` table, 10
reviews/user/day, an override path, and a remaining-count endpoint.

PRD: PRD 8. Depends on: #${C03}.
EOF
)")

C05=$(create_issue "C05: PRD 9a attachments" "cycle" "$(cat <<EOF
Supabase Storage signed uploads and the \`submission_attachments\` table/repo.

PRD: PRD 9. Depends on: #${C03}.
EOF
)")

C06=$(create_issue "C06: PRD 9b+9c report permalink, history, feedback" "cycle" "$(cat <<EOF
Report permalink + history endpoints, plus feedback/vote endpoints. Merged
into one cycle (both are small endpoint sets) to fit the Sept 13 internal
deadline.

PRD: PRD 9. Depends on: #${C05}.
EOF
)")

C08=$(create_issue "C08: PRD 9d retention" "cycle,blocked" "$(cat <<EOF
12-month anonymization job, a user-facing deletion endpoint, and a disclosure-
copy placeholder.

PRD: PRD 9. Depends on: #${C05}, #${C06}. Blocked (async) on **D-3** (Nicky):
disclosure copy.
EOF
)")

C09=$(create_issue "C09: PRD 11 alerting" "cycle,blocked" "$(cat <<EOF
A notifier with severity classes and throttling, posting to the same Slack
app the team already uses.

PRD: PRD 11. Depends on: #${C01}. Blocked on a 5-minute Nicky step: paste the
webhook/token.
EOF
)")

C10=$(create_issue "C10: Frontend 1 - scaffold" "cycle,blocked" "$(cat <<EOF
Vite + React + TypeScript + Tailwind scaffold, auth screens, static serving
from the Fly app.

PRD: PRD 10. Depends on: #${C03}. Blocked on **D-4** (Nicky): confirm the
stack choice.
EOF
)")

C11=$(create_issue "C11: Frontend 2 - single-page submission flow" "cycle" "$(cat <<EOF
Submission form + SSE progress, inline on one page (no page-to-page nav, per
the June-huddle decision), plus the raw-data disclaimer the product must show
before a user submits.

PRD: PRD 10. Depends on: #${C10}.
EOF
)")

C12=$(create_issue "C12: Frontend 3 - report" "cycle" "$(cat <<EOF
Verdict display, finding cards showing both severity AND friction
(\`remediation_outlook\`/\`not_fixable\`), the three explicit null states (no
finding / insufficient information / technical failure - never silently
omitted), and voting.

PRD: PRD 10. Depends on: #${C11}, #${C06}.
EOF
)")

C13=$(create_issue "C13: Frontend 4 - chat, history, account settings" "cycle" "$(cat <<EOF
Chat UI, a session-expired state, permalinks/history, and an account settings
screen with password change and account+data deletion (required for privacy
compliance per the June huddle).

PRD: PRD 10. Depends on: #${C12}, #${C06}.
EOF
)")

C14=$(create_issue "C14: Frontend 5 - polish" "cycle,blocked" "$(cat <<EOF
Mobile layout, WCAG AA pass, a rate-limit badge, and a privacy modal.

PRD: PRD 10. Depends on: #${C13}, #${C04}. Blocked (async) on **D-5**
(Nicky): verdict/error copy.
EOF
)")

C15=$(create_issue "C15: Prod readiness" "cycle,blocked" "$(cat <<EOF
Prod Fly app, CORS locked down from \`*\` to the real origin, a secrets
audit, and health checks.

PRD: N/A (infra). Depends on: #${C02}, #${C10}. Blocked on **D-6** (Nicky):
session policy - default assumption is accepting the in-memory session store
for beta - and **D-7**: domain name.
EOF
)")

C16=$(create_issue "C16: PRD 7 corpus tooling" "cycle,blocked" "$(cat <<EOF
Offline corpus-replay CLI: cases in, through the pipeline, findings +
\`prompt_hash\` out as CSV. The corpus itself stays human-owned.

PRD: PRD 7 (flagged there as the project's biggest risk). Depends on: #${C01}.
Blocked on **D-8** (Nicky): case format, and lining up a second annotator.
EOF
)")

C17=$(create_issue "C17: E2E hardening" "cycle,blocked" "$(cat <<EOF
Buffer cycle: fixes arising from Nicky's full staging walkthrough.

Depends on: #${C14}. Blocked on a 1-hour Nicky E2E pass.
EOF
)")

C18=$(create_issue "C18: Launch checklist + execution" "cycle,blocked" "$(cat <<EOF
Smoke tests, an alert-path test, and the go/no-go call.

Depends on: all prior cycles. Blocked on Nicky's go/no-go.
EOF
)")

echo "==> Conformance audit (week 1)"
create_issue "Conformance audit: June-huddle decisions vs. code/PRDs" "conformance" "$(cat <<'EOF'
Verify each June-huddle product decision against current code and PRDs; file a
`conformance` issue for anything missing, or a PRD-edit PR for anything the
code already does that the PRDs don't document. See docs/team/product-manager.md
(section: Conformance).

Checklist:
- [ ] Severity AND friction both surface per finding (remediation_outlook / not_fixable)
- [ ] Three null states are explicit, never silently excluded (no finding / insufficient information / technical failure)
- [ ] Raw-data disclaimer exists in the UI/report, not just in prompt footers
- [ ] Single-page submission -> progress -> report flow (no page-to-page nav)
- [ ] Settings dashboard: password change + account/data deletion
- [ ] Single extraction pass: context reviewer extracts once, all reviewers receive the extracted structured output
- [ ] Retry reason is recorded in the DB
- [ ] Token count is captured post-submission via tokenizer on stored inputs
- [ ] Walk-away verdict logic matches PRD intent
EOF
)" >/dev/null

echo "==> Post-launch backlog"
create_issue "Post-launch backlog" "post-launch" "$(cat <<'EOF'
Real, scoped work explicitly deferred past Sept 16. Add one line per item as
it's identified; don't let this become a dumping ground for vague ideas (see
docs/team/product-manager.md, section: Ideas).

- [ ] Chrome extension (ChatGPT/Claude/Gemini/Perplexity) to submit analysis directly from those tools
- [ ] Prompt provenance tracking beyond prompt_hash
- [ ] Thinking-block summaries surfaced to the user
- [ ] Multi-provider reviewer adapter (pending the Opus vs. Gemini 3.7 Flash comparison from C16)
EOF
)" >/dev/null

echo "==> Done"
