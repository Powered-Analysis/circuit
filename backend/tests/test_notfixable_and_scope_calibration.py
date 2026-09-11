"""
Cross-cutting `not_fixable` calibration + two scope-completeness anchors across the
seven critique reviewers — falsifying tests written from PRD 5/PRD 6, independent of
the implementation. Backlog item 4 of issue #43 ("per-category content of the seven
critique reviewers — failure-mode enumeration, severity/`not_fixable` calibration
anchors per PRD 5/6").

Note on scope: PRD 6's "Size and Variance Scope" section (small_sample.py's governing
spec) was substantively rewritten by the 2026-09-10 PRD-first conformance sweep tied to
issue #149 (open, `cycle`+`blocked`, ratified draft awaiting the combined reviewer-rename
PR that closes #87/#108/#135/#149). That issue's own text reserves "any new prompt-text
test" for the SDET to write once the engineer's swap lands, replacing the file's
never-human-reviewed placeholder body wholesale — writing a keyword-matching discrepancy
test against that placeholder now would just duplicate already-tracked, already-staffed
work and would need rewriting the moment the ratified draft lands. Deferred, not a gap in
this run's coverage.

## `not_fixable` default-to-false safety anchor

Governing spec: PRD 5 §Unfixability Calibration (P0) — "When in doubt, leave
`not_fixable = false`: most findings — even Critical ones — are remediable... and should
route to Needs Revision rather than Walk Away." PRD 5's own Outstanding Questions flags
why this matters: "a false `not_fixable` on a Critical finding produces a false Walk Away
(the costliest possible verdict error)." PRD 6 §Per-Finding Output Conformance repeats the
same meaning for its four reviewers. This is a cross-cutting invariant that must never
silently regress out of any of the seven prompts — exactly the class of test
docs/team/sdet.md step 3.4 names.

## Two scope-completeness anchors

Governing spec, in each case a specific P0 instruction distinct from the general
`not_fixable` framing above:
  - PRD 5 §DGP (Data Generating Process) Reviewer Scope: "Selection bias is multi-source
    by nature — a single analysis can contain multiple distinct selection issues. The
    reviewer must surface all distinct issues as separate findings (not a consolidated
    catch-all)."
  - PRD 6 §Per-Finding Output Conformance: "For Data Visualization, evidence may
    reference an uploaded figure by `submission_attachments.position`."

All tests in this file pass against current `main` — regression guards for correct
existing behavior, not discrepancy findings. Exercised as pure string/regex assertions on
the assembled system prompts — no network boundary crossed, so nothing is mocked.
"""
from __future__ import annotations

import re

import pytest

from app.models.output import ReviewerCategory
from app.reviewers import build_reviewer_registry

_REGISTRY = build_reviewer_registry()

# Tolerates the minor wording variants actually used across the seven prompts:
# "When in doubt, set not_fixable=false." / "If in doubt, set `not_fixable=false`."
_DEFAULT_FALSE_PATTERN = re.compile(
    r"(?:when|if) in doubt.{0,80}not_fixable\s*=\s*false", re.IGNORECASE | re.DOTALL
)


@pytest.mark.parametrize("category", list(ReviewerCategory))
def test_every_reviewer_defaults_not_fixable_to_false_when_in_doubt(category):
    """PRD 5 §Unfixability Calibration's default-to-false fallback must survive in every
    one of the seven reviewer prompts, since a false `not_fixable` on a Critical finding
    is the costliest possible verdict error (a false Walk Away)."""
    prompt = _REGISTRY[category].system_prompt
    assert _DEFAULT_FALSE_PATTERN.search(prompt), (
        f"{category.value}: expected a 'when/if in doubt, not_fixable=false' safety "
        "default per PRD 5 §Unfixability Calibration; not found in the live prompt"
    )


def test_selection_bias_reviewer_requires_separate_findings_for_each_distinct_issue():
    """PRD 5 §DGP (Data Generating Process) Reviewer Scope: selection bias is
    multi-source by nature, so a single analysis with several distinct selection issues
    must produce separate findings, never a consolidated catch-all."""
    prompt = _REGISTRY[ReviewerCategory.selection_bias].system_prompt.lower()
    assert "multi-source" in prompt and "separate finding" in prompt, (
        "PRD 5 requires the DGP/Selection Bias reviewer to surface each distinct "
        "selection issue as its own finding, never consolidated into one catch-all"
    )


def test_data_visualization_reviewer_ties_evidence_to_figure_submission_position():
    """PRD 6 §Per-Finding Output Conformance: Data Visualization evidence must
    reference the specific uploaded figure by its `submission_attachments.position`
    (e.g., "Figure 1, the bar chart titled ...") rather than an unlabeled description."""
    prompt = _REGISTRY[ReviewerCategory.data_visualization].system_prompt.lower()
    assert "submission position" in prompt, (
        "PRD 6 requires Data Visualization findings to reference the uploaded figure "
        "by its submission position; not found in the live prompt's evidence guidance"
    )
