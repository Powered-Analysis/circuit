"""
Measurement reviewer prompt (PRD 5) — falsifying tests written from the spec and issue,
independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd5_prose_reviewers.md, "Measurement Reviewer Scope"
(§Functional Requirements, P0).

Issue #89 ("Measurement Reviewer Prompt") acceptance criteria, per Nicky's authoritative
comment ("Use this version"): a four-quality framework — Specific, Accurate, Reliable,
Feasible — replacing the prior five-failure-mode prompt.

Closed by PR #113, "Replace measurement reviewer prompt with four-quality framework".
Exercised here as pure string assertions on the assembled system prompt — no network
boundary crossed, so nothing is mocked. Per the SDET independence rule, these tests are
derived from PRD 5 and issue #89 only, never from PR #113's description or rationale.

ARBITRATION (PR #120, Nicky's 2026-09-07 comment): this file originally also asserted
two PRD 5 §Measurement Reviewer Scope requirements the live #89 prompt did not meet —
naming "Correlation vs. Causation" in its out-of-scope framing (line 57), and using the
word "Critical" to anchor domain-specific severity (§Severity Calibration, P0). Nicky
arbitrated that "the Measurement prompt (#89) should be treated as canonical" and asked
the PM to update the PRDs to match, rather than the code being wrong. Per the SDET
charter's revision procedure, a failing assertion may only be adjusted because Nicky
arbitrated it — those two tests are removed here for that reason, not on this loop's own
judgment. PRD 5 catching up is tracked in the tracking issue referenced from PR #120's
feedback map; if PRD 5 §Measurement Reviewer Scope still names these requirements after
that issue is closed, that is a fresh discrepancy, not a resurrection of this one.
"""
from __future__ import annotations

from app.models.output import ReviewerCategory
from app.reviewers import build_reviewer_registry
from app.reviewers._critique_base import common_preamble

_REGISTRY = build_reviewer_registry()
_MEASUREMENT_PROMPT = _REGISTRY[ReviewerCategory.measurement].system_prompt
_MEASUREMENT_BODY = _MEASUREMENT_PROMPT[len(common_preamble("Measurement")):]


def test_measurement_prompt_defines_the_four_qualities_per_issue_89():
    """Issue #89's authoritative prompt text organizes Measurement's review instructions
    around four named qualities of a good measure."""
    for quality in ("Specific", "Accurate", "Reliable", "Feasible"):
        assert quality in _MEASUREMENT_BODY, (
            f"issue #89's four-quality framework names {quality!r} as one of the "
            "qualities of a good measure; missing from the live prompt"
        )
