<!--
Filled out by the senior-engineer agent for every claude/* cycle PR.
Write for a technical-but-not-full-time-SWE reviewer: plain language, jargon defined inline.
See docs/engineering/code-review-principles.md and docs/team/operating-agreement.md.
-->

## What changed

<!-- One or two sentences. What does this PR do, in plain language? -->

## Why

<!-- What problem this solves or what it unblocks. Reference the cycle issue and PRD section(s). -->

Closes #

PRD reference(s):

## How to verify (~10 minutes)

<!-- Numbered, concrete steps a non-author can follow. Prefer the test harness or a curl against a
     locally running `./run.sh` instance over "trust the code". -->

1.
2.
3.

## Risk & rollback

<!-- What's the blast radius if this is wrong? Is it additive (safe to revert) or does it touch
     something stateful (a migration, a stored value) where rollback needs more care? -->

## Notes for the reviewer

<!-- The 2-4 specific spots in this diff where a reviewer will most likely stop and wonder "why
     this way" — answer them here before they have to ask. Not a restatement of every file changed. -->

## Test status

<!-- Confirm the existing suite passes. This PR does not add or modify anything under backend/tests/
     — test authorship belongs to the separate SDET loop (see docs/team/sdet.md). -->

- [ ] `uv run pytest` passes from `backend/`
- [ ] No files under `backend/tests/` are touched by this diff
