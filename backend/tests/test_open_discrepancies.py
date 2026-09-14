"""
The open spec-vs-code discrepancy register, as code.

The external V&V audit (2026-09-13) found ~24 known divergences sitting in
GitHub issues and prose with no test between them -- its #1 process finding was
that the discrepancy protocol had "no mechanical form," so a green suite hid
them. This file is that mechanical form: each open divergence is one
`xfail(strict=True)` test asserting the RESOLVED / desired behavior. It fails
today and self-clears the moment the engineer's fix lands (xpass -> strict
failure), which forces the pin to be removed and, where relevant, replaced with
a plain passing test. `pytest -m discrepancy -ra` prints the live register.

Each pin's `reason=` names the governing spec plus the CPO decision or issue
that settles the direction. Where a divergence needs a production entrypoint
that does not exist yet, the pin imports the SDET-proposed contract (recorded
in the engineer handoff) so the falsifying test defines the interface the fix
must satisfy -- spec-first, per docs/team/sdet.md.

Five pins from the original audit batch have since been resolved and removed
from this register (their fixes landed, and each self-cleared as an xpass
per the mechanism above): #213 (90-day retention scrub) -> its own real-DB
behavioral suite in test_retention_scrub.py; #215 (server-side consent) ->
test_account_consent.py; #216 (Gate 1 rejection persistence) ->
test_gate1_rejection_persistence.py; #217 (critique_log partial_failure) ->
the DB-backed tests appended to test_critique_log_lifecycle.py; #214
(prompts provenance registry) -> its own real-DB behavioral suite in
test_prompts_provenance.py.

No pins are currently open. The next divergence found re-populates this file.
"""
from __future__ import annotations
