"""
Outliers reviewer prompt (PRD 6) — falsifying tests written from the ratified
issue text, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd6_computation_reviewers.md, "Outliers
Scope (P0)".

Issue #151 ("Outliers Reviewer Prompt") acceptance criteria: replace the
never-human-reviewed PRD 6 placeholder body in `outliers.py` with a
Nicky-authored prompt. The ratified text lives in the issue's comment thread,
not in the issue body's own draft template — Nicky's final comment ("You can
treat my decisions here as canonical... Agree on your scope boundaries
additions.") ratifies her original comment plus the two Scope Boundaries
subsections added in review (vs. Missing Data, vs. Size and Variance) as the
exact text to ship. That ratification explicitly overrides PRD 6 in two
respects the tests below deliberately do NOT assert: PRD 6's "absent outlier
discussion on outlier-prone data" P0 trigger is knowingly dropped ("with
outliers, the obvious default is non-removal, so silence is not a finding"),
and the section header is "### Defining Outliers", not the issue body's own
"### Defining Good Outliers" template ("not worth blocking on"). Asserting
either would falsify an already-arbitrated decision, not find a real gap.

Closed by PR #237, "Replace Outliers reviewer prompt with Nicky's canonical
draft". Exercised as pure string assertions on the assembled system prompt —
no network boundary crossed, so nothing is mocked.
"""
from __future__ import annotations

import re

from app.models.output import ReviewerCategory
from app.reviewers import build_reviewer_registry
from app.reviewers._critique_base import (
    _COMMON_STYLE_FOOTER,
    _LIMITATION_AWARE_FOOTER,
    common_preamble,
)

_REGISTRY = build_reviewer_registry()
_OUTLIERS_PROMPT = _REGISTRY[ReviewerCategory.outliers].system_prompt
_PREFIX_LEN = len(common_preamble("Outliers"))
_SUFFIX_LEN = len(_LIMITATION_AWARE_FOOTER + _COMMON_STYLE_FOOTER)
_OUTLIERS_BODY = _OUTLIERS_PROMPT[_PREFIX_LEN : len(_OUTLIERS_PROMPT) - _SUFFIX_LEN]

_CANONICAL_NAMES = {
    re.search(r"You are the (.+?) Reviewer\.", _REGISTRY[c].system_prompt).group(1)
    for c in ReviewerCategory
}


def test_outliers_prompt_has_ratified_section_structure():
    """The ratified draft's own section order, verbatim headers."""
    headers = [
        "## Your Review Domain: Outliers",
        "### Scope",
        "### Defining Outliers",
        "### Review Instructions",
        "### Scope Boundaries",
        "### Not Fixable",
    ]
    positions = [_OUTLIERS_BODY.find(h) for h in headers]
    assert all(p != -1 for p in positions), (
        f"missing one of the ratified section headers: {headers}"
    )
    assert positions == sorted(positions), (
        "ratified section headers are present but out of the issue #151 order"
    )


def test_outliers_prompt_defaults_to_no_findings_when_outliers_unmentioned_or_cleared():
    """Ratified Scope section: retention is the status quo, so an analyst who
    never raises outliers (or says they checked and found none) gets no
    findings — this is the specific, narrower-than-PRD-6 rule Nicky ratified
    in place of PRD 6's 'absent outlier discussion' trigger."""
    assert "you have nothing to review and must issue no findings" in _OUTLIERS_BODY
    assert "never penalize an analyst for keeping extreme data points" in _OUTLIERS_BODY


def test_outliers_prompt_forbids_not_fixable_determination_entirely():
    """Ratified Not Fixable section is stricter than the issue body's original
    'only when outlier and signal cannot be separated' framing: it forbids
    the determination outright."""
    assert 'must **never** issue a "Not Fixable" determination' in _OUTLIERS_BODY


def test_outliers_prompt_caps_severity_short_of_critical():
    """Ratified Calibrating Severity subsection: findings default to Standard;
    Critical is reserved and 'virtually never' reached."""
    assert "virtually never rise to the level of a **Critical Finding**" in _OUTLIERS_BODY
    assert "**Standard Findings**" in _OUTLIERS_BODY


def test_outliers_prompt_states_scope_boundary_vs_missing_data():
    """Added in review, explicitly agreed by Nicky ('Agree on your scope
    boundaries additions'): extremity (Outliers) vs. absence (Missing Data)."""
    assert "**Outliers versus Missing Data**" in _OUTLIERS_BODY
    assert "You audit records that are present but extreme" in _OUTLIERS_BODY


def test_outliers_prompt_states_scope_boundary_vs_size_and_variance():
    """Added in review, explicitly agreed by Nicky: distribution shape
    (Outliers) vs. spread-as-uncertainty (Size and Variance)."""
    assert "**Outliers versus Size and Variance**" in _OUTLIERS_BODY
    assert "spread as a measure of estimation uncertainty" in _OUTLIERS_BODY


def test_outliers_prompt_prose_scope_boundaries_name_exactly_the_four_adjacent_reviewers():
    """`test_reviewer_shared_preamble.py::test_out_of_scope_cross_references_use_canonical_roster_names`
    only matches the "→ X Reviewer" arrow syntax, so it vacuously passes for
    this reviewer: the ratified Scope Boundaries section is written in prose
    ("The Measurement reviewer audits...", "The DGP reviewer audits...")
    with no arrows at all. This test covers that gap directly — issue #151's
    ratified boundaries name exactly Measurement, DGP, Missing Data, and Size
    and Variance (added in review), never Causality, Data Visualization, or
    Outliers itself."""
    referenced = set(re.findall(r"\b[Tt]he ([A-Z][\w]*(?:\s(?:and\s)?[A-Z][\w]*)*) [Rr]eviewer\b", _OUTLIERS_BODY))
    assert referenced <= _CANONICAL_NAMES, f"unknown reviewer name(s) referenced: {referenced - _CANONICAL_NAMES}"
    assert referenced == {"Measurement", "DGP", "Missing Data", "Size and Variance"}
