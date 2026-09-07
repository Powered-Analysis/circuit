"""
Measurement reviewer prompt (PRD 5) — falsifying tests written from the spec and issue,
independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd5_prose_reviewers.md, "Measurement Reviewer Scope"
(§Functional Requirements, P0):

  - Line 57: "Out of scope: sampling errors (Selection Bias) and causal claims
    (Correlation vs. Causation)." — Measurement must defer causal-claim critique to the
    Correlation vs. Causation reviewer, not just sampling/DGP issues to Selection Bias.
  - §Severity Calibration (P0, lines 79-85): "Your own review instructions name the
    Critical cases specific to your domain" (per the shared preamble's Finding Severity
    section) — for Measurement: Critical = "headline metric doesn't measure what the
    conclusion claims"; Standard = "proxy used without acknowledgment but directionally
    aligned; composite cited without explaining components but conclusion doesn't hinge
    on it."

Issue #89 ("Measurement Reviewer Prompt") acceptance criteria, per Nicky's authoritative
comment ("Use this version"): a four-quality framework — Specific, Accurate, Reliable,
Feasible — replacing the prior five-failure-mode prompt.

Closed by PR #113, "Replace measurement reviewer prompt with four-quality framework".
Exercised here as pure string assertions on the assembled system prompt — no network
boundary crossed, so nothing is mocked. Per the SDET independence rule, these tests are
derived from PRD 5 and issue #89 only, never from PR #113's description or rationale.
"""
from __future__ import annotations

import re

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


def test_measurement_out_of_scope_names_causal_claims_per_prd5():
    """PRD 5 §Measurement Reviewer Scope (line 57) names two out-of-scope failure
    classes for Measurement: sampling errors (deferred to Selection Bias) and causal
    claims (deferred to Correlation vs. Causation). The live prompt's scope-boundary
    text only defers sampling/DGP issues; it never mentions causal claims or the
    Correlation vs. Causation reviewer at all."""
    assert "Correlation vs. Causation" in _MEASUREMENT_BODY, (
        "PRD 5 requires Measurement to name causal claims as out of scope, deferred to "
        "the Correlation vs. Causation reviewer, but the live prompt never mentions it "
        f"(body: {_MEASUREMENT_BODY!r:.200})"
    )


def test_measurement_prompt_names_domain_specific_severity_criteria_per_prd5():
    """PRD 5 §Severity Calibration is P0 and requires each reviewer's own review
    instructions to name the Critical/Standard cases specific to its domain — the
    shared preamble's Finding Severity section explicitly delegates this ('Your own
    review instructions name the Critical cases specific to your domain — treat the
    two lists as one'). For Measurement, PRD 5 spells out the anchor: Critical is a
    headline metric that doesn't measure what the conclusion claims. The live prompt's
    category-specific body never uses the word 'Critical' (or 'Standard') at all, so it
    supplies no domain-specific severity anchor for the model to apply."""
    assert re.search(r"\bCritical\b", _MEASUREMENT_BODY), (
        "PRD 5 §Severity Calibration requires Measurement's own instructions to name "
        "domain-specific Critical criteria (e.g. a headline metric that doesn't measure "
        "the conclusion's construct); the live prompt's category body never says "
        "'Critical'"
    )
