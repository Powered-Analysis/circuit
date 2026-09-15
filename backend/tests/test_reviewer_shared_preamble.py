"""
Shared critique-reviewer preamble (PRD 5 / PRD 6) — falsifying tests written from the
spec and issue, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd5_prose_reviewers.md, "Technical Considerations":
  - "The three reviewers should share a common prompt header (style guidelines,
    structured output schema, schema reminder) and differ only in the
    category-specific portion. Reduces drift, single place to iterate style or
    schema changes." PRD 6 explicitly reuses whatever prompt pattern converges
    here (prd5, "Integration Points").
  - "Each system prompt must accomplish: scope definition (with explicit
    cross-references to the other reviewers), failure-mode enumeration ...".

Issue #79 ("Common preamble for reviewers?"): proposes a preamble naming all seven
reviewers by role and instructing each to stay "scoped specifically to the
inferential errors in your domain" — "Do not report inferential errors which are
not part of your review domain."

Closed by PR #86, "Add shared preamble to the seven critique reviewers" (issue #79).
Exercised here as pure string/attribute assertions on the assembled system prompts —
no network boundary crossed, so nothing is mocked.
"""
from __future__ import annotations

import re

import pytest

from app.models.output import ReviewerCategory
from app.reviewers import build_reviewer_registry
from app.reviewers._critique_base import common_preamble

# The seven reviewer instances, keyed by category, built the same way the dispatcher does.
_REGISTRY = build_reviewer_registry()

_ALL_CATEGORIES = list(ReviewerCategory)

_COMPUTATION_NATIVE = {
    ReviewerCategory.size_and_variance,
    ReviewerCategory.missing_data,
    ReviewerCategory.outliers,
    ReviewerCategory.data_visualization,
}
_PROSE_NATIVE = set(_ALL_CATEGORIES) - _COMPUTATION_NATIVE


def _self_name(system_prompt: str) -> str:
    """Extracts the reviewer's own displayed name from "You are the X Reviewer."."""
    match = re.search(r"You are the (.+?) Reviewer\.", system_prompt)
    assert match, "expected a 'You are the X Reviewer.' self-identification line"
    return match.group(1)


def test_common_preamble_substitutes_reviewer_name_with_no_leftover_placeholder():
    rendered = common_preamble("Something Specific")
    assert "You are the Something Specific Reviewer." in rendered
    assert "{reviewer}" not in rendered


def test_common_preamble_shares_identical_text_across_different_names():
    """Two renders differing only by reviewer name should be identical once the name
    is substituted back — falsifies any per-call drift in the shared template."""
    a = common_preamble("Alpha").replace("Alpha", "{reviewer}")
    b = common_preamble("Beta").replace("Beta", "{reviewer}")
    assert a == b


@pytest.mark.parametrize("category", _ALL_CATEGORIES)
def test_every_reviewer_system_prompt_starts_with_the_shared_preamble(category):
    """PRD 5 §Technical Considerations: all reviewers share a common prompt header and
    differ only in the category-specific portion — so every system prompt's prefix,
    up to the reviewer's own name substitution, must be the shared preamble."""
    prompt = _REGISTRY[category].system_prompt
    name = _self_name(prompt)
    assert prompt.startswith(common_preamble(name))


def test_common_preamble_lists_all_seven_reviewers_by_name():
    """Issue #79's preamble proposal names all seven reviewers in the shared roster.

    Checked once against common_preamble() itself, not per built reviewer: the roster
    lives in the *shared* header, and test_every_reviewer_system_prompt_starts_with_the_shared_preamble
    already proves every reviewer's system prompt is prefixed with exactly this rendered
    text, so whatever the roster contains here is guaranteed present in all seven —
    re-deriving it from each of the seven registry entries would just be re-testing the
    same fact seven times."""
    canonical_names = {_self_name(_REGISTRY[c].system_prompt) for c in _ALL_CATEGORIES}
    assert len(canonical_names) == 7, "expected seven distinct self-declared reviewer names"
    rendered = common_preamble("Placeholder")
    for name in canonical_names:
        assert f"**{name}**" in rendered, f"shared preamble roster is missing {name!r}"


def _out_of_scope_references(prompt: str, canonical_names: frozenset[str] = frozenset()) -> list[str]:
    """Sibling-reviewer names a prompt's Scope Boundaries / Out of Scope section
    names, in any convention actually in use: the older `→ X Reviewer` arrow
    syntax; the prose form the ratified Missing Data (#150) and Outliers (#151)
    drafts use instead ("The DGP reviewer audits...", "The Size and Variance
    reviewer ..."); or the `**X vs. Y:**` header form the ratified Data
    Visualization draft (#152) uses ("**Size & Variance vs. Data
    Visualization:**"). Restricted to Title-Case-word sequences after
    "the"/"The" so it doesn't swallow ordinary lowercase prose (e.g. "the
    realized distribution") on the way to a much later, unrelated "reviewer"
    — found the hard way while writing this against outliers.py's Scope
    Boundaries text.

    The `**X vs. Y:**` form is only treated as a sibling cross-reference when
    Y is itself a canonical roster name -- a reviewer also uses this heading
    style for purely internal concept pairs it is contrasting within its own
    scope (causality.py's "**Unit Effect vs. Aggregates:**"), which is not a
    cross-reviewer reference at all."""
    arrow = re.findall(r"→\s*(.+?) Reviewer\b", prompt)
    prose = re.findall(r"\b[Tt]he ([A-Z][\w]*(?:\s(?:and\s)?[A-Z][\w]*)*) [Rr]eviewer\b", prompt)
    vs_pairs = re.findall(r"\*\*([A-Z][\w &]*?) vs\. ([A-Z][\w &]*?):\*\*", prompt)
    vs_header = [left for left, right in vs_pairs if right in canonical_names]
    return arrow + prose + vs_header


_OUT_OF_SCOPE_CATEGORIES = [
    pytest.param(
        c,
        marks=[
            pytest.mark.discrepancy,
            pytest.mark.xfail(
                strict=True,
                reason=(
                    "OPEN (CLAUDE.md: 'The roster names must match each reviewer's "
                    "self-name and its Out of Scope cross-references'): the ratified "
                    "Data Visualization draft (issue #152, shipped in PR #239) "
                    "cross-references 'Size & Variance' (ampersand) in its Scope "
                    "boundaries section, but the roster's actual self-declared name "
                    "(size_and_variance.py's 'You are the Size and Variance "
                    "Reviewer.') spells it out with 'and'. Engineer: fix the "
                    "cross-reference in data_visualization.py to the canonical "
                    "name. Then this xpasses."
                ),
            ),
        ],
    )
    if c is ReviewerCategory.data_visualization
    else c
    for c in _ALL_CATEGORIES
]


@pytest.mark.parametrize("category", _OUT_OF_SCOPE_CATEGORIES)
def test_out_of_scope_cross_references_use_canonical_roster_names(category):
    """CLAUDE.md's stated invariant: 'The roster names must match each reviewer's
    self-name and its Out of Scope cross-references' — a stray/renamed cross-reference
    (e.g. an old 'Small Sample Reviewer' name after a rename) would point the model at
    a sibling that doesn't match the roster it was just shown.

    CORRECTED (PR #120, Nicky's 2026-09-08 comment): the CLAUDE.md sentence only
    constrains cross-references *if* a reviewer has any — it does not require every
    reviewer to carry a `→ X Reviewer` cross-reference in the first place. The original
    version of this test asserted `referenced` was non-empty, which was too strict, and
    then had to carve `measurement` out of the parametrization as a special case once
    issue #89's canonical prompt shipped with zero cross-references. Dropping the
    non-empty assertion makes the check vacuously (and correctly) pass for any reviewer
    with no cross-references, so `measurement` no longer needs an exception — it's
    parametrized over every category again.

    EXTENDED (test-debt backlog issue #43): matching only the `→` arrow syntax made
    this vacuously pass for reviewers whose Scope Boundaries prose names siblings
    without an arrow (Missing Data #150, Outliers #151) — the roster-name typo/rename
    this test exists to catch could hide there undetected. `_out_of_scope_references`
    now also matches the prose form. This checks referential integrity only (is the
    name a real, current roster entry) — not which siblings a reviewer chooses to
    name or how, which is the reviewer's own substantive scope decision, not this
    test's concern (see Nicky's 2026-09-11 ruling on PR #176 against asserting
    specific SME-authored prompt wording).

    EXTENDED AGAIN (PR #239 / issue #152): the ratified Data Visualization draft
    introduced a third citation convention, `**X vs. Y:**` headers, which
    `_out_of_scope_references` now also parses (gated on Y being a canonical
    name itself, so it doesn't false-positive on causality.py's internal
    `**Unit Effect vs. Aggregates:**` heading). data_visualization is pinned
    with a discrepancy xfail below since this extension surfaces a real,
    pre-existing roster-name mismatch."""
    canonical_names = {_self_name(_REGISTRY[c].system_prompt) for c in _ALL_CATEGORIES}
    prompt = _REGISTRY[category].system_prompt
    referenced = _out_of_scope_references(prompt, frozenset(canonical_names))
    for name in referenced:
        if name == "other":
            continue  # generic catch-all ("-> other reviewers"), not a specific sibling name
        assert name in canonical_names, (
            f"{category} cross-references {name!r}, which does not match any "
            f"reviewer's self-declared roster name {canonical_names}"
        )


@pytest.mark.parametrize("category", _ALL_CATEGORIES)
def test_reviewer_never_lists_itself_as_an_out_of_scope_cross_reference(category):
    """'Stay in your lane' framing (issue #79) implies a reviewer defers to *other*
    reviewers for out-of-scope failure modes — never to itself."""
    prompt = _REGISTRY[category].system_prompt
    own_name = _self_name(prompt)
    referenced = re.findall(r"→\s*(.+?) Reviewer\b", prompt)
    assert own_name not in referenced


@pytest.mark.parametrize("category", sorted(_COMPUTATION_NATIVE, key=str))
def test_computation_native_reviewers_carry_limitation_aware_footer(category):
    """PRD 6's four computation-native reviewers can't see the raw dataset and must
    disclose that limitation per finding (CLAUDE.md: '_LIMITATION_AWARE_FOOTER —
    appended only to the four PRD 6 ... reviewers'). The footer's heading is
    'No Access to Raw Data' since Nicky's canonical prompt rewrite (4fb601a)."""
    prompt = _REGISTRY[category].system_prompt
    assert "## No Access to Raw Data" in prompt


@pytest.mark.parametrize("category", sorted(_PROSE_NATIVE, key=str))
def test_prose_native_reviewers_omit_limitation_aware_footer(category):
    """PRD 5's tl;dr: prose-native reviewers 'ship as full-confidence findings,
    without the limitation framing PRD 6's computation-native reviewers carry.'"""
    prompt = _REGISTRY[category].system_prompt
    assert "## No Access to Raw Data" not in prompt


def test_only_data_visualization_reviewer_is_multimodal():
    """CLAUDE.md: 'data_visualization is the only multimodal = True reviewer.'"""
    for category, reviewer in _REGISTRY.items():
        expected = category is ReviewerCategory.data_visualization
        assert reviewer.multimodal is expected, (
            f"{category}.multimodal was {reviewer.multimodal}, expected {expected}"
        )


def test_every_reviewer_has_a_distinct_prompt_hash():
    """Each reviewer's category-specific body (and its own name substitution into the
    shared preamble) must actually differ — a copy-paste that left two reviewers with
    an identical assembled system prompt would collide here."""
    hashes = {category: reviewer.prompt_hash for category, reviewer in _REGISTRY.items()}
    assert len(set(hashes.values())) == len(hashes), f"prompt_hash collision: {hashes}"


@pytest.mark.parametrize("category", _ALL_CATEGORIES)
def test_prompt_hash_matches_sha256_of_the_live_system_prompt(category):
    """prompt_hash (CLAUDE.md: 'sha256(system_prompt)[:12]') must track the *live*
    assembled prompt so a shared-footer edit re-hashes all seven automatically,
    without a reviewer file of its own changing."""
    import hashlib

    reviewer = _REGISTRY[category]
    expected = hashlib.sha256(reviewer.system_prompt.encode("utf-8")).hexdigest()[:12]
    assert reviewer.prompt_hash == expected
