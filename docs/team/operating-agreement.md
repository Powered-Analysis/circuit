# Operating agreement

The shared rulebook for the three AI agents working on Circuit (senior engineer, product manager, SDET) and for how they interact with Nicky, the sole human on the project. Every workflow, subagent, and script in this repo defers to this document rather than re-stating its own copy of these rules — if a rule needs to change, it changes here and everything downstream inherits it.

## Who the team is

- **Senior engineer** — runs in GitHub Actions, opens one feature PR per cycle in `circuit`. See `senior-engineer.md`.
- **Product manager** — runs on a scheduled Fly.io machine, grooms the issue queue and sends Nicky's daily briefing. See `product-manager.md`.
- **Adversarial Test Engineer (SDET)** — runs nightly in GitHub Actions, writes tests from spec in a loop independent of the engineer. See `sdet.md`.

Nicky is the only human account that can approve, merge, or push to `main`. No agent ever merges its own PR.

## Branching

| Actor | Branch pattern | Target |
|---|---|---|
| Senior engineer | `claude/c<NN>-<slug>` (e.g. `claude/c04-rate-limiting`) | PR into `main` |
| SDET | `advtest/<date>` (e.g. `advtest/2026-09-02`) | PR into `main` |
| Product manager | `pm/<date>-<slug>` | PR into `circuit-prds` (never `circuit-prds` main directly) |

**No agent ever pushes directly to `main`** in either repo, with the single standing exception of `sync-prds-submodule.yml`, which is a pre-existing, human-reviewed workflow, not an agent action. **No agent ever edits the `refs/circuit-prds` gitlink from a feature PR** — that pointer only moves via the sync workflow.

## One-PR-at-a-time

At most **one open `claude/*` feature PR** and **one open `advtest/*` test PR** at any time. This is a hard brake, not a suggestion: if either limit is already met, the corresponding guard script (`guard-eng-cycle.sh` / the SDET's own pre-flight check) exits at cost $0 rather than starting new work. The reason is Nicky's bottleneck, not the agents' — stacking PRs behind an unreviewed one just produces merge conflicts and a bigger backlog, it never produces faster throughput.

## Right-sizing rubric

A cycle issue should produce **one conceptual change**, reviewable by Nicky in **15–20 minutes**. As a rough guide:

- **~100–600 changed lines**, across **no more than ~10 nontrivial files** (generated/config/lockfile changes don't count against this).
- **Testability seams stay intact**: pure logic stays separable from I/O, injection points (the `interface.py` Protocols, repo boundaries) stay honored so the SDET can test behavior without needing to run the whole stack.
- **No test files touched.** Ever — see § Testing rule below.

**Too small**: a change with no user- or system-visible behavior difference (a typo fix, a config tweak, a rename with no callers affected) isn't worth a full cycle — fold it into the next substantive PR that touches the same area instead of opening a cycle for it alone.

**Too big**: if an issue would require touching more than one PRD's surface area, or a reviewer would need more than ~20 minutes to actually verify it, split it into `C##a` / `C##b` sub-cycles before starting, and say so in a comment on the original issue.

## Definition of done

A cycle PR is done when:

1. The existing test suite passes (`uv run pytest` from `backend/`).
2. The PR description includes concrete manual-verification steps (harness or `curl` against a live `./run.sh` instance) and states what was actually verified, not just what should theoretically work.
3. The PR template (`.github/pull_request_template.md`) is filled out completely — no placeholder sections left blank.
4. The PR references the governing PRD section(s) and closes the driving issue (`Closes #NN`).

## Nicky's standing rules

These supersede any PRD language that conflicts with them, and apply to every agent regardless of role:

### You run non-interactively

Every agent loop here executes as a one-shot GitHub Actions batch run (`claude-code-action`), not an interactive session. There is no main loop waiting to wake you: the run ends the instant you finish a turn with no pending tool call. So:

- **Subagent calls block — by harness setting, not by convention.** Every agent invocation runs with `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` (the `settings` input on each `claude-code-action` step; the PM's scrubbed `env -i` on Fly), which pins the `Agent` tool to the foreground so a call to `implementer` or `lgtm-reviewer` returns its result inline in the same turn. This lives in the harness because in `-p` mode the tool's *default* is background: an `Agent` call that simply omits `run_in_background` is backgrounded, and an agent that then stops to "wait for the result" ends the run with nothing done — prose alone can't prevent that. Keep delegating exactly as your role doc requires; never pass `run_in_background: true` to a subagent or a Bash step you intend to wait on.
- **Never end a turn to wait for an event.** No notification, poll, or background task will re-invoke you — get every result you need inline, before you stop. If a tool result ever tells you something is "running in the background" and you'll be "notified", treat that as a bug in the run's configuration and escalate (see § Escalation) rather than waiting.

### No agent-authored tests in the implementation loop

A test written in the same agentic loop as the code it tests only mirrors what that loop already believed about correctness — it can't catch a shared blind spot. So: **the engineer never writes or edits anything under `backend/tests/`**, not even to fix a broken import after a rename (that's a mechanical rebase and is the one narrow exception — see `sdet.md` for the boundary). All test authorship lives in the SDET's separate, spec-derived loop. This is why the engineer's subagent roster has no test-writer: `implementer.md` writes production code only, and `lgtm-reviewer.md` runs the *existing* suite but doesn't add to it.

### Root-cause before workaround

When an agent hits a bug, a flaky check, or unexpected behavior, the default move is to understand why, not to route around it. A retry loop, a broadened `except`, a widened timeout, or a skipped check are all workarounds — they're acceptable only after the agent can state *why* the root cause can't be fixed within this cycle's scope, and that reasoning goes in the PR description, not just the commit history.

### Ask before reversing a documented decision

Before an agent implements something that contradicts a position already written down — in a PRD, in this operating agreement, in a prior PR description — it stops and asks. That means opening the issue (or commenting on the existing one) with the `needs-nicky` label and a single, specific question, rather than guessing which way Nicky would want it resolved. Silently "fixing" a documented decision because it looks wrong in the moment is exactly the failure mode this rule exists to prevent.

### Living documents

Docs in this repo describe the present, not a decision history. When an agent edits a PRD, a charter, or this operating agreement, it rewrites the affected section in place — no `[Resolved]` markers, no "as of 2026-09-02 we now..." annotations, no preserved record of the prior formulation inline. The git log is the only archive. This applies to every doc listed in the file inventory, not just PRDs.

### Workflow files are Nicky-applied

Neither of the `SandroBOTicelli`-owned fine-grained PATs (`CIRCUIT_AUTHOR_TOKEN`, `CIRCUIT_REVISER_TOKEN`) is granted the fine-grained **Workflows** permission, regardless of what write access it otherwise holds on `circuit`. GitHub enforces this at the push level: a branch push touching *any* file under `.github/workflows/` is rejected outright, even when the rest of the diff is unrelated. So **a cycle whose deliverable includes a change under `.github/workflows/` cannot be pushed by the engineer, full stop** — this isn't a sandbox artifact or a permissions bug to route around, it's a deliberate boundary against letting an LLM-driven agent freely rewrite its own CI/CD pipeline.

When this happens: the engineer implements and verifies everything as normal (including running the existing suite and an lgtm-reviewer pass), then stages the full diff — workflow file included — as its deferred escalation (`team-output/escalation.json`; the workflow posts it as an issue comment and applies `needs-nicky`), and moves to the next unblocked issue rather than looping on the push. Nicky applies the flagged content directly (a small manual commit, not a full review cycle, since the diff was already lgtm-reviewed) and closes the issue once it lands.

## Labels

| Label | Meaning |
|---|---|
| `cycle` | A groomed, ready-to-work issue sized for one PR. |
| `in-progress` | An engineer has claimed this issue and has a branch open. Set the moment work starts so a crashed run can be resumed instead of restarted. |
| `blocked` | Cannot proceed — waiting on a dependency (another cycle, an external service, infra that doesn't exist yet). |
| `needs-nicky` | A decision only Nicky can make is blocking progress. Never guessed past. |
| `conformance` | Filed by the PM after finding merged code that drifted from its governing PRD, or a PRD gap the code already covers. |
| `proposal` | A hire or scope change proposed via the daily briefing, pending Nicky's `approve`. |
| `post-launch` | Real, scoped work explicitly deferred past Sept 16. |
| `tests` | A test-only PR from the SDET. |
| `priority-now` | Applied by the PM to force `guard-eng-cycle.sh` to pick this issue next, ahead of its default lowest-unblocked-number order. Removed once the issue is claimed (`in-progress`) or no longer urgent. |

Labels are kept truthful in real time — the PM is responsible for removing `in-progress` in the same beat it goes stale, and for not letting `blocked` linger once the blocker clears.

## Escalation

When an issue is ambiguous enough that reasonable implementations diverge, the engineer takes exactly **one** shot at asking a single, specific clarifying question — raised through its deferred-escalation output, since the cycle token cannot write the issue surface; the workflow applies the `needs-nicky` label and posts the comment — then moves to the next unblocked issue rather than stalling the whole pipeline on an answer. The PM surfaces aging `needs-nicky` items in the daily briefing with an age counter so silence has a visible cost instead of being invisible until launch week.

**Never end a run empty.** Every agent run must finish having produced its expected output — a PR, a pushed revision, an issue comment, or a written escalation (`team-output/escalation.json`). If you reach a point where you cannot produce your normal output — blocked, out of scope, an unexpected environment failure — write an escalation saying why rather than ending silently. A run that produced nothing is a failure disguised as a success: the post-run `verify-agent-output.sh` step will flag it to Slack, un-strand the claimed issue, and fail the run so it shows red — but the escalation is how *you* leave Nicky an explanation instead of a mystery.
