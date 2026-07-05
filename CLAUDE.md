# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## PRD reference (`refs/circuit-prds`)

`refs/circuit-prds` is a **git submodule** of [`Powered-Analysis/circuit-prds`](https://github.com/Powered-Analysis/circuit-prds) — the documentation-only repo holding this app's PRDs and specs (see its own `CLAUDE.md` for its structure). Treat it as **read-only reference context**, not a place to make edits from this repo:

- If it's empty after a fresh clone, run `git submodule update --init --recursive`.
- Its SHA is kept current automatically — a workflow in this repo (`.github/workflows/sync-prds-submodule.yml`) bumps it and commits to `main` whenever `circuit-prds/main` moves. Don't hand-edit `refs/circuit-prds`'s pinned commit; let the workflow (or `git submodule update --remote refs/circuit-prds`) do it.
- When a PRD needs changing, make that change in the `circuit-prds` repo itself, not here.
