"""
Cross-cutting `not_fixable` calibration + scope-completeness anchors across the seven
critique reviewers — falsifying tests written from PRD 5/PRD 6, independent of the
implementation. Backlog item 4 of issue #43 ("per-category content of the seven
critique reviewers — failure-mode enumeration, severity/`not_fixable` calibration
anchors per PRD 5/6").

## Revision history (PR #176, Nicky's 2026-09-11 review)

Rebased onto `main` after PR #177 ("Rename reviewers to DGP / Causality / Size and
Variance and swap in their prompts") merged, which both (a) renamed
`ReviewerCategory.selection_bias` to `.dgp` (mechanical fix applied below, per
docs/team/sdet.md's rename exception) and (b) replaced the DGP and Size and Variance
prompt bodies wholesale with their ratified drafts (issues #108, #149).

Nicky's review flagged `test_every_reviewer_defaults_not_fixable_to_false_when_in_doubt`
as testing an invalid premise: it required every one of the seven independently
SME-authored domain sections to restate the same "when/if in doubt, not_fixable=false"
sentence verbatim, but the seven prompts are not written to share language, only to meet
the substantive PRD expectations. The actual cross-cutting safety net (PRD 5
§Unfixability Calibration's "when in doubt, leave not_fixable = false") lives once in
the *shared* `common_preamble` (RECALL OVER PRECISION section) that every reviewer's
prompt is prefixed with — see `test_reviewer_shared_preamble.py`'s
`test_every_reviewer_system_prompt_starts_with_the_shared_preamble`, which already
proves that prefix relationship for all seven. Testing the invariant once against the
shared preamble (below) is therefore both sufficient and honest about what is actually
guaranteed, instead of demanding seven independent restatements. A sweep of the rest of
`backend/tests/` for the same "expects mechanistic prompt language" failure mode (per
Nicky's request) found no other instance — the other prompt-content tests
(`test_measurement_reviewer_prompt.py`'s four-quality framework,
`test_reviewer_shared_preamble.py`'s structural/roster checks) anchor to spec-named
terms or to the shared preamble itself, not to guessed-at phrasing in independently
authored domain sections.

Rebasing also surfaced a second, unrelated discrepancy in the DGP scope-completeness
anchor below — see that test's docstring.
"""
from __future__ import annotations

import re

from app.models.output import ReviewerCategory
from app.reviewers import build_reviewer_registry
from app.reviewers._critique_base import common_preamble

_REGISTRY = build_reviewer_registry()


def test_shared_preamble_keeps_not_fixable_conservative_by_default():
    """PRD 5 §Unfixability Calibration (P0): "When in doubt, leave `not_fixable = false`:
    most findings — even Critical ones — are remediable... and should route to Needs
    Revision rather than Walk Away." PRD 5's own Outstanding Questions flags why this
    matters: "a false `not_fixable` on a Critical finding produces a false Walk Away
    (the costliest possible verdict error)." PRD 6 §Per-Finding Output Conformance
    repeats the same meaning for its four reviewers.

    This lives once in the shared `common_preamble`, not restated per-reviewer (see this
    file's module docstring for why checking it there, a single time, is the right level
    per Nicky's PR #176 review comment). `test_reviewer_shared_preamble.py` already
    proves every one of the seven system prompts is prefixed with this exact shared
    text, so a regression here is guaranteed to propagate to all seven without needing
    to re-check each one independently.
    """
    preamble = common_preamble("Placeholder").lower()
    assert "not_fixable" in preamble and "conservative" in preamble, (
        "expected the shared preamble to instruct reviewers to keep `not_fixable` "
        "conservative by default (PRD 5 §Unfixability Calibration); not found"
    )


def test_dgp_reviewer_requires_separate_findings_for_each_distinct_issue():
    """PRD 5 §DGP (Data Generating Process) Reviewer Scope (currently pinned
    `refs/circuit-prds` submodule): "Selection bias is multi-source by nature — a single
    analysis can contain multiple distinct selection issues. The reviewer must surface
    all distinct issues as separate findings (not a consolidated catch-all)."

    DISCREPANCY (found while rebasing this PR onto PR #177): the pre-#177
    `selection_bias.py` prompt stated this instruction verbatim ("Selection bias is
    multi-source by nature... Surface each distinct issue as a separate finding. Do not
    consolidate separate issues..."). PR #177 replaced that file's body byte-for-byte
    with the ratified draft from issue #108 (per #177's own PR body: "transcribed
    byte-for-byte from the ratified drafts"), and issue #108's draft does not contain
    this instruction anywhere — unlike the Assignment-Axis scope move also in #108,
    which Nicky explicitly confirmed in that issue's thread, there is no discussion
    anywhere on #108 of dropping the multi-source/separate-findings requirement. PRD 5
    still states it. This looks like an unflagged omission from the prompt rewrite
    rather than a deliberate, ratified scope change, so it is left here as a failing
    discrepancy per docs/team/sdet.md's discrepancy protocol rather than adjusted to
    match the shipped prompt. Filed as issue-tracked follow-up; see this PR's revision
    comment for the map.
    """
    prompt = _REGISTRY[ReviewerCategory.dgp].system_prompt.lower()
    assert "multi-source" in prompt and "separate finding" in prompt, (
        "PRD 5 requires the DGP reviewer to surface each distinct selection issue as "
        "its own finding, never consolidated into one catch-all; not found in the live "
        "prompt (see this test's docstring — PR #177 dropped this instruction when it "
        "swapped in issue #108's ratified draft)"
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


# --- Size and Variance failure-mode anchors (PRD 6 §Size and Variance Scope) ---
#
# Deferred in this PR's original submission because the reviewer's prompt body was, at
# the time, an admittedly never-human-reviewed placeholder awaiting issue #149's
# ratified draft (see PR #176's opening description). #149 has since landed via PR
# #177, replacing the placeholder wholesale — these four anchors were the specific gaps
# identified against the placeholder and are now checked against the live prompt.

_SIZE_AND_VARIANCE_PROMPT = _REGISTRY[ReviewerCategory.size_and_variance].system_prompt.lower()


def test_size_and_variance_reviewer_flags_evidence_of_absence_fallacy():
    """PRD 6 §Size and Variance Scope: "'Evidence of absence' fallacy — treating a
    non-significant result or a CI spanning the null as proof of no effect or of group
    equivalence, rather than failure to detect a difference." This is the fallacy's own
    name (a fixed term of art), not paraphrased SDET wording, so it is a durable anchor
    rather than a guess at prompt phrasing."""
    assert "evidence of absence" in _SIZE_AND_VARIANCE_PROMPT, (
        "PRD 6 requires the Size and Variance reviewer to flag the evidence-of-absence "
        "fallacy; not found in the live prompt"
    )


def test_size_and_variance_reviewer_flags_graded_significance_language():
    """PRD 6 §Size and Variance Scope: "Graded significance language — treating
    statistical significance as a spectrum ('marginally significant', 'trending toward
    significance', 'highly significant') rather than a binary threshold condition."
    Checks for at least one of the PRD's own quoted example phrases, which the reviewer
    is meant to name as things to flag, not for the SDET's paraphrase of the concept."""
    example_phrases = ("marginally significant", "trending toward significance", "highly significant")
    assert any(phrase in _SIZE_AND_VARIANCE_PROMPT for phrase in example_phrases), (
        "PRD 6 requires the Size and Variance reviewer to flag graded-significance "
        f"language; none of {example_phrases!r} found in the live prompt"
    )


def test_size_and_variance_reviewer_flags_confidence_interval_overlap_fallacy():
    """PRD 6 §Size and Variance Scope: "Confidence-interval-overlap fallacy —
    concluding two estimates do or don't differ from CI overlap alone without a formal
    test." Matched as a loose proximity pattern (overlap mentioned near confidence
    interval/CI) rather than one exact sentence, since this is a substantive check on a
    named failure mode, not on the SME's specific wording of it."""
    pattern = re.compile(r"(confidence interval|\bci\b).{0,80}overlap|overlap.{0,80}(confidence interval|\bci\b)")
    assert pattern.search(_SIZE_AND_VARIANCE_PROMPT), (
        "PRD 6 requires the Size and Variance reviewer to flag the confidence-interval-"
        "overlap fallacy; no confidence-interval/overlap pairing found in the live prompt"
    )


def test_size_and_variance_reviewer_flags_grain_mismatched_sample_size():
    """PRD 6 §Size and Variance Scope: "Unstated or grain-mismatched sample size —
    overall N not reported, or the reported N is at the wrong unit of analysis for the
    estimand (e.g., pageviews counted where the claim operates at the unique-visitor
    level)." Matched on the PRD's own canonical example (pageviews vs. unique visitors)
    together with "unit of analysis", since that pairing is the spec's own illustration
    of the failure mode rather than SDET-invented phrasing."""
    assert "unit of analysis" in _SIZE_AND_VARIANCE_PROMPT and "pageview" in _SIZE_AND_VARIANCE_PROMPT, (
        "PRD 6 requires the Size and Variance reviewer to flag grain-mismatched sample "
        "size (e.g. pageviews counted where the estimand is at the unique-visitor "
        "level); not found in the live prompt"
    )
