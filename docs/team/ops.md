# Ops runbook

Operational reference for running the three-agent team: secrets, recovery steps, cost controls, and the DST re-phase note. Design rationale lives in the plan history; this document only tracks what's true *now* — update it in place when something changes rather than appending a changelog.

## Secrets map

| Secret / var | Where it lives | Used by | Never appears in |
|---|---|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | GitHub Actions secret (`circuit` repo) + Fly secret (`circuit-pm` app) | Every Claude invocation (engineer, SDET, PM) — authenticates against Nicky's subscription plan credits, not API billing | Claude's own env on Fly (env is scrubbed before `claude -p` runs); never printed by any script |
| `SLACK_BOT_TOKEN` | GHA secret + Fly secret | `scripts/team/slack-post.sh`, `ops/pm-agent/bin/slack-fetch-replies.sh` | Claude's env anywhere — only the privileged wrapper scripts read it |
| `SLACK_CHANNEL_ID` | GHA secret (not sensitive, but stored as a secret for consistency with the other Slack values) + Fly env | Same scripts as above | — |
| `SUBMODULE_SYNC_TOKEN` | GHA secret (already exists) | `sync-prds-submodule.yml`; submodule fetch step in `eng-cycle.yml`/`eng-revise.yml`/`adv-tests.yml`; the PM's git credential on Fly for pushing PR branches to `circuit-prds` | The engineer/SDET's own Claude process (only used in checkout/push steps around it) — **does** enter the PM's Claude process env on Fly as `GH_TOKEN`, since grooming needs live `gh` access; see the note above |
| `ANTHROPIC_API_KEY` | Not set by default | Documented **fallback only** — see § Fallback below | — |

General rule: secrets are handed to privileged wrapper scripts and workflow steps, not to the Claude process, with one deliberate exception: the PM's `claude -p` process on Fly receives `GH_TOKEN` (the `SUBMODULE_SYNC_TOKEN` PAT) directly in its scrubbed env, because `product-manager.md` requires it to groom the issue queue via live `gh` calls rather than through a deferred output file the way the Slack post and PRD-PR steps work. `SLACK_BOT_TOKEN`/`SLACK_CHANNEL_ID` stay out of every Claude process entirely, on both GHA and Fly. On GHA, Claude writes plain output files (`team-output/slack-message.json`, `team-output/prd-pr-request.json`) and a separate, non-Claude step posts/pushes them. `--disallowedTools "Bash(curl *)"` is set on every Claude invocation (engineer, SDET, and the PM) as defense-in-depth — it matters most for the PM, which both reads untrusted external content (PR diffs, Slack replies) and holds a real push-scoped credential in-process.

## Cost knobs

- **$0 guards before every Claude invocation** — `guard-eng-cycle.sh` and the SDET's own pre-flight check exit before spending anything if there's nothing to do (open PR already exists, no new merges since last run).
- **`--max-turns` caps** on every workflow (`eng-cycle.yml` 120, `eng-revise.yml` 60, `adv-tests.yml` 60) and **`timeout-minutes`** job limits (75 / 45 / — respectively) bound worst-case spend per run regardless of guard logic.
- **One-open-PR rule** halts the whole pipeline the moment Nicky is the bottleneck, rather than letting agents keep spending while work piles up unreviewed.
- **Fly machine stops itself** after the entrypoint exits — compute cost is close to $0 idle; only the `pm_data` volume (~$0.15–$0.30/mo) is a standing cost.
- Set a spend limit in the Anthropic Console as a last-resort backstop independent of any of the above.
- Rough steady-state estimate: $10–25/day of plan-credit-equivalent API load across all three agents, plus ~$0.20/mo Fly storage.

## Fallback: OAuth → API key

All agents currently authenticate via `CLAUDE_CODE_OAUTH_TOKEN`, sharing Nicky's subscription rate-limit windows. If those limits get crowded, or Anthropic's policy on third-party/CI use of plan credits changes, the fallback is a **one-secret swap per environment**:

1. Set `ANTHROPIC_API_KEY` as a GHA secret and a Fly secret.
2. In each workflow's `claude-code-action` step, replace the `claude_code_oauth_token` input with the API key equivalent (consult the action's current input name at swap time — don't assume it hasn't changed).
3. In `ops/pm-agent/entrypoint.sh`, swap which env var is passed through the scrubbed environment.
4. No charter, prompt, or workflow logic changes — this is purely an auth-plumbing swap.

The PM's briefing is responsible for noticing and flagging rate-limit crowding before it becomes an outage; treat a briefing note about this as an actionable signal, not background noise.

## DST re-phase (November)

The PM's Fly `--schedule daily` is phase-anchored by wall-clock UTC at first boot (~10:00 UTC, chosen to land at ~6:00am ET). Fly's schedule does not itself track US daylight saving — when clocks change in November, ~10:00 UTC will drift to ~5:00am or ~7:00am ET depending on direction. **Fix**: once, in the days after the US DST transition, manually `fly machine start` the PM app at the wall-clock UTC time that corresponds to the desired ~6:00am ET, which re-anchors the daily schedule going forward. This is a single manual action, not a config change.

## Recovery playbook

| Symptom | Recovery |
|---|---|
| Engineer workflow failed mid-cycle | Check the `if: failure()` Slack alert for the error. The branch was pushed after its first commit and the issue is still `in-progress`, so the next trigger (merge event or the 7:15am cron net) resumes the same branch rather than starting over. |
| PM never posted today | `eng-cycle.yml`'s guard checks for today's briefing and posts a dead-man's-switch alert if it's missing. Check `fly logs -a circuit-pm` first; if the machine never booted, `fly machine start` it manually. |
| PM run posted a "PM run failed" fallback message | The entrypoint's trap caught an error before reaching the normal briefing post. Read `fly logs -a circuit-pm` for the actual failure; common causes are a `gh`/git auth expiry on the PAT or a Slack API error. |
| `pm_data` volume lost or corrupted | Restore from Fly's daily snapshot (5-day retention: `fly volumes snapshots list` / `fly volumes create --snapshot-id`). If unrecoverable, the ledger is degraded but not fatal — reconstruct `decisions`/`pace` state from Slack history and GitHub issue/PR state; expect one noisy briefing while it rebuilds context. |
| Bot workflow appears to have triggered itself | Shouldn't happen by construction (`claude[bot]` fails every `login == 'nickybell'` filter, the action can't author a formal PR review, and the merge trigger requires both `merged == true` and a `claude/` head ref) — if it does, treat it as a bug in the trigger conditions and fix the workflow's `if:`, don't just disable the workflow. |
| GHA PR isn't triggering CI | Check the PR was opened via the Claude GitHub App's installation token, not the default `GITHUB_TOKEN` — the latter never triggers other workflows on the PRs it creates. Re-verify the app is installed and granted on `circuit` (manual step M1). |
| Nicky silent for >24h on a `needs-nicky` item | Expected and handled, not an incident: the one-open-PR rule already stopped new work from stacking, and the PM ages the item visibly in each briefing rather than guessing an answer. |
