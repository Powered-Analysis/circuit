# Ops runbook

Operational reference for running the three-agent team: secrets, recovery steps, cost controls, and the DST re-phase note. Design rationale lives in the plan history; this document only tracks what's true *now* — update it in place when something changes rather than appending a changelog.

## Secrets map

| Secret / var | Where it lives | Used by | Never appears in |
|---|---|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | GitHub Actions secret (`circuit` repo) + Fly secret (`circuit-pm` app) | Every Claude invocation (engineer, SDET, PM) — authenticates against Nicky's subscription plan credits, not API billing | Claude's own env on Fly (env is scrubbed before `claude -p` runs); never printed by any script |
| `SLACK_BOT_TOKEN` | GHA secret (`circuit` + `circuit-prds` repos) + Fly secret | `scripts/team/slack-post.sh` (copied unmodified into `circuit-prds` for `pm-revise.yml`'s failure alert), `ops/pm-agent/bin/slack-fetch-replies.sh` | Claude's env anywhere — only the privileged wrapper scripts read it |
| `SLACK_CHANNEL_ID` | GHA secret (`circuit` + `circuit-prds` repos; not sensitive, but stored as a secret for consistency with the other Slack values) + Fly env | Same scripts as above | — |
| `CIRCUIT_AUTHOR_TOKEN` | GHA secret (`circuit` repo) — fine-grained PAT owned by the `SandroBOTicelli` machine account, scoped to `circuit` only: Contents/Issues/Pull requests write, Workflows no access | `adv-tests.yml`/`eng-cycle.yml` (`github_token` for the originating-PR tier); `sync-prds-submodule.yml` (push credential) | Claude's process only receives it as the action's scoped `github_token` input, never as a raw env var |
| `CIRCUIT_REVISER_TOKEN` | GHA secret (`circuit` repo) — fine-grained PAT owned by `SandroBOTicelli`, scoped to `circuit` only: Contents/Issues write, Pull requests **read**, Workflows no access | `eng-revise.yml`/`sdet-revise.yml` (`github_token` for the revise tier — no revise pass opens a PR) | Same as above |
| `CIRCUIT_READ_TOKEN` | GHA secret (`circuit` + `circuit-prds` repos) — fine-grained PAT owned by `SandroBOTicelli`, uniformly read-only (Contents/Issues/Pull requests/Actions), Workflows no access | Submodule-init step in `adv-tests.yml`/`eng-cycle.yml`/`eng-revise.yml`/`sdet-revise.yml`/`sync-prds-submodule.yml`; on Fly, the PM's git credential for repo clones/fetch (`entrypoint.sh` step 1) and `gather-pm-context.sh`'s read-only `gh` calls | Every Claude process, on both GHA and Fly — it's used only in checkout/pre-fetch steps that run around the agent, never inside it |
| `CIRCUIT_PRDS_WRITE_TOKEN` | Fly secret (`circuit-pm` app) + GHA secret (`circuit-prds` repo) — fine-grained PAT owned by `SandroBOTicelli`, scoped to `circuit-prds` only: Contents/Pull requests write | `entrypoint.sh` step 6 / `open-prd-pr.sh` — pushes the PM's staged `pm/*` branch and opens the PRD PR; `pm-revise.yml`'s `github_token` (the revise agent's push credential on the `pm/*` branch) | On Fly, Claude's env and the clone/fetch step (which uses `CIRCUIT_READ_TOKEN`) |
| `PM_GROOMING_TOKEN` | Fly secret (`circuit-pm` app) + GHA secret (`circuit-prds` repo) — a fine-grained PAT owned by `SandroBOTicelli`, scoped to the `circuit` repo alone: Issues read/write, Pull requests read, Metadata read. No push/contents access to either repo. | The PM's `claude -p` process itself, as `GH_TOKEN` in its scrubbed env, so its live grooming calls (`gh issue create`/`edit`/label) authenticate without holding push-scoped credentials; `pm-revise.yml`'s Claude env, so the revise agent can file `conformance` issues in `circuit` when a revision decision creates code work (`product-manager.md` § Revision step 4) | The engineer/SDET's process (they don't groom); the outer `entrypoint.sh` script (clones/pre-fetch use `CIRCUIT_READ_TOKEN`, the PRD-PR push uses `CIRCUIT_PRDS_WRITE_TOKEN`) |
| `ANTHROPIC_API_KEY` | Not set by default | Documented **fallback only** — see § Fallback below | — |

General rule: secrets are handed to privileged wrapper scripts and workflow steps, never a push-scoped credential to the Claude process itself. The PM's `claude -p` process is the one agent that needs *some* live `gh` write access in-process (`product-manager.md` requires grooming the issue queue directly, not through a deferred output file the way the Slack-post and PRD-PR steps work) — it gets `PM_GROOMING_TOKEN`, a narrow PAT that can create/edit issues and labels on `circuit` but cannot push to either repo, instead of the broader `CIRCUIT_READ_TOKEN`/`CIRCUIT_PRDS_WRITE_TOKEN` the outer script uses. `SLACK_BOT_TOKEN`/`SLACK_CHANNEL_ID` stay out of every Claude process entirely, on both GHA and Fly. On GHA, Claude writes plain output files (`team-output/slack-message.json`, `team-output/prd-pr-request.json`) and a separate, non-Claude step posts/pushes them. `--disallowedTools "Bash(curl *)"` is set on every Claude invocation (engineer, SDET, and the PM) as defense-in-depth — it matters most for the PM, which reads untrusted external content (PR diffs, Slack replies) alongside a real GitHub write credential.

Every Claude invocation also runs with `--permission-mode bypassPermissions`. None of these agents have a human present to approve a tool-use prompt, so without it every substantive action (Edit, Write, Bash, spawning a subagent) is silently denied and the run burns its turn budget doing nothing — this is exactly what happened on the first real `eng-cycle.yml` run (16 turns, $0.68, 7 permission denials, no branch/PR/comment). The actual safety boundary for unattended CI agents isn't per-tool prompting, it's everything else already in place: narrowly-scoped machine-account PATs, `disallowedTools` denying curl specifically, an ephemeral runner with no access beyond this one repo, and the operating agreement's own hard boundaries (never push to main, one open PR at a time, no touching `backend/tests/`).

## Provisioning `PM_GROOMING_TOKEN`

A one-time manual step before the PM's first deploy — GitHub fine-grained PATs can't be minted via `gh`/API, only the web UI:

1. github.com → Settings → Developer settings → Fine-grained tokens → Generate new token.
2. Resource owner: `Powered-Analysis`. Repository access: **Only select repositories** → `circuit` (not `circuit-prds` — the PM never grooms issues there).
3. Permissions: **Issues** → Read and write. **Pull requests** → Read-only. (Metadata read-only is auto-included.) Leave Contents at no access — this token must never be able to push.
4. `fly secrets set PM_GROOMING_TOKEN=<token> -a circuit-pm`. Not a GHA secret — only the PM ever uses it.
5. Set an expiration and calendar-remind before it lapses; a fine-grained PAT can't be set to never expire beyond 1 year.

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
| PM run posted a "PM run failed" fallback message | The entrypoint's trap caught an error before reaching the normal briefing post. Read `fly logs -a circuit-pm` for the actual failure; common causes are a `gh`/git auth failure on a PAT (see the next row) or a Slack API error. |
| git/`gh` auth failing anywhere | Read the error text — it names the fix. "Invalid username or token" means GitHub doesn't recognize the credential at all: the stored value is stale (the PAT was regenerated — regeneration invalidates the old value instantly) or mangled (truncated, trailing newline). "Repository not found" or 403 means the token is live but its grants are wrong — fix repo access/permissions on the GitHub token page instead. When rotating any PAT, update **every** home the secrets map lists for it: GHA secrets via `gh secret set <NAME> -R Powered-Analysis/<repo>` in each repo that holds it, and on Fly `fly secrets set --stage -a circuit-pm <NAME>=…` followed by a `fly machine update` — staged values don't reach the machine until an update bakes them (see `ops/pm-agent/README.md` § Secrets). |
| `pm_data` volume lost or corrupted | Restore from Fly's daily snapshot (5-day retention: `fly volumes snapshots list` / `fly volumes create --snapshot-id`). If unrecoverable, the ledger is degraded but not fatal — reconstruct `decisions`/`pace` state from Slack history and GitHub issue/PR state; expect one noisy briefing while it rebuilds context. |
| Bot workflow appears to have triggered itself | Shouldn't happen by construction (`SandroBOTicelli` fails every `login == 'nickybell'` filter, it can't author a formal PR review on its own PR, and the merge trigger requires both `merged == true` and a `claude/` head ref) — if it does, treat it as a bug in the trigger conditions and fix the workflow's `if:`, don't just disable the workflow. |
| GHA PR isn't triggering CI | Check the PR was opened via the `CIRCUIT_AUTHOR_TOKEN`/`CIRCUIT_REVISER_TOKEN` PAT, not the default `GITHUB_TOKEN` — the latter never triggers other workflows on the PRs it creates. If the PR is authored by `SandroBOTicelli` but CI still didn't fire, the failure mode is a misconfigured `github_token` input on the `claude-code-action` step, not a missing app grant. |
| Nicky silent for >24h on a `needs-nicky` item | Expected and handled, not an incident: the one-open-PR rule already stopped new work from stacking, and the PM ages the item visibly in each briefing rather than guessing an answer. |
