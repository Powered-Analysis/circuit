# circuit
Monorepo for the Circuit app.

## Getting the PRDs

The `refs/circuit-prds` directory is a git submodule pointing at [`Powered-Analysis/circuit-prds`](https://github.com/Powered-Analysis/circuit-prds), the docs-only repo of PRDs and specs this app is built against. Clone with submodules, or initialize them after the fact:

```bash
git clone --recurse-submodules https://github.com/Powered-Analysis/circuit.git
# or, on an existing clone:
git submodule update --init --recursive
```

The submodule SHA advances automatically: the moment `circuit-prds/main` moves, a workflow there (`notify-circuit.yml`) pings `sync-prds-submodule.yml` here, which commits the bump to `main`. Run `git config --local submodule.recurse true` once so `git pull` keeps the local checkout in sync too.

## Why Circuit Exists

> **Powered Analysis rewires the self-concept of every leader who ever said, *"I'm not a data person."*** Circuit is the tool that makes the new self-concept hold up in daily work. Every time the user uses Circuit to review an AI-generated analysis, they are doing data work — the kind of judgment-led interrogation that *"real data people"* do. That repetition is how the identity rewire calcifies.

## What Circuit Does (One-Line)

A skeptical reviewer for AI-generated analysis. Circuit doesn't do the analysis — it critiques analysis someone else (usually an AI) did. Findings are mapped to error categories with severity, plain-English evidence, and a copy-paste prompt the user can take back to their analytics tool. The audience is the non-technical leader whose company has gone AI-first and who has started producing analysis that used to be someone else's job.

## Core Design Principles

1. **Critic, not analyst.** Circuit reviews AI output; it does not produce analysis.
2. **Poses questions, doesn't answer them.** Each finding surfaces potential errors or pitfalls so the user can go back to their analytics tool and resolve them. "Walk away" is a legitimate verdict.
3. **Users never write code.** The audience is non-technical leaders. GUI only — no CLI, no R/Python package.
4. **The output *is* the product.** A structured critique report with severity and evidence. Same artifact across all versions; only the depth of evidence changes.

## DevOps architecture

Circuit is built by a small team of AI agents coordinated across two repos — [`circuit-prds`](https://github.com/Powered-Analysis/circuit-prds) (product: PRDs and specs) and this repo (engineering) — each with three surfaces: **code**, **issues**, and **pull requests**. Nicky is the only human: the only account that reviews, merges, or pushes to either `main`.

Two principles govern permissions:

1. **Workflow-level `permissions:` blocks are read-only.** Every write a workflow performs rides a fine-grained PAT (owned by the `SandroBOTicelli` machine account) injected into the specific step that needs it.
2. **Tokens are DRY.** One PAT per distinct permission shape — six in total. `docs/team/ops.md` holds the authoritative secrets map.

```mermaid
flowchart LR
    NICKY(["Nicky — CEO<br/>sole reviewer & merger"])
    SLACK[("Slack")]

    subgraph PMG["PM agents"]
        PM["PM — daily cron<br/>(Fly machine circuit-pm)"]
        PMR["PM revise<br/>(pm-revise.yml)"]
    end

    subgraph PRDS["circuit-prds"]
        PC["Code — PRDs & specs"]
        PI["Issues"]
        PP["Pull requests"]
    end

    subgraph CIRCUIT["circuit"]
        CC["Code"]
        CI["Issues"]
        CP["Pull requests"]
    end

    subgraph ENGG["Engineering agents"]
        ENG["Senior engineer<br/>(eng-cycle.yml)"]
        ENGR["Eng revise<br/>(eng-revise.yml)"]
        SDET["SDET — nightly<br/>(adv-tests.yml)"]
        SDETR["SDET revise<br/>(sdet-revise.yml)"]
    end

    PM -->|"RW code · issues · PRs"| PRDS
    PMR -->|"RW code · issues · PRs"| PRDS
    PM -->|"R code+PRs · RW issues"| CIRCUIT
    PMR -->|"R code+PRs · RW issues"| CIRCUIT
    PM <-->|"briefing + replies"| SLACK

    ENG -->|"RW code+PRs · R issues"| CIRCUIT
    SDET -->|"RW code+PRs · R issues"| CIRCUIT
    ENGR -->|"RW code · issues · PRs"| CIRCUIT
    SDETR -->|"RW code · issues · PRs"| CIRCUIT
    ENGG -->|"R PRD code (pinned submodule)"| PC

    PRDS -.->|"new issue · comment · PR review"| PMR
    CIRCUIT -.->|"claude/* merge · daily cron"| ENG
    CIRCUIT -.->|"issue · comment · PR review"| ENGR
    CIRCUIT -.->|"tests-labeled issue · advtest/* review"| SDETR

    NICKY -->|"review · merge · issues"| CIRCUIT
    NICKY -->|"review · merge · issues"| PRDS
    NICKY <-->|"daily briefing thread"| SLACK
```

Solid arrows are access (R = read, RW = read + write); dotted arrows are the events that wake each agent.

| Agent | Wakes on | circuit (code / issues / PRs) | circuit-prds (code / issues / PRs) | Token |
|---|---|---|---|---|
| PM | Daily Fly cron | R / RW / R | RW / RW / RW | `PM_GROOMING_TOKEN` + `CIRCUIT_PRDS_WRITE_TOKEN` |
| PM revise | prds issue · issue comment · PR comment/review | R / RW / R | RW / RW / RW | same pair |
| Senior engineer | `claude/*` PR merge · daily cron | RW / R / RW | R (submodule) / — / — | `CIRCUIT_AUTHOR_TOKEN` |
| Eng revise | circuit issue · comment · PR review | RW / RW / RW | R (submodule) / — / — | `CIRCUIT_REVISER_TOKEN` |
| SDET | Nightly cron | RW / R / RW | R (submodule) / — / — | `CIRCUIT_AUTHOR_TOKEN` |
| SDET revise | `tests`-labeled issue · `advtest/*` PR review | RW / RW / RW | R (submodule) / — / — | `CIRCUIT_REVISER_TOKEN` |

The coordination contract: **the PM instructs engineering by filing issues in `circuit`; engineering never writes into `circuit-prds`** (it reads the PRDs through the pinned submodule — the specs are the raw material of every cycle, so read access there is structural, not optional). The engineer/SDET *cycle* agents hold no issue-write credential at all — the workflow claims their issue for them, and anything they need to say on the issue surface is staged as a deferred `team-output/escalation.json` that a wrapper step posts on the revise tier. The PM's Slack access (daily briefing out, replies in) is mediated by wrapper scripts, so the bot token never enters an agent process.