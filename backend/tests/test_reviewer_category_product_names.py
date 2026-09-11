"""
Reviewer product-name rename (DGP / Causality / Size and Variance) —
falsifying tests written from spec and issue, independent of the
implementation.

Governing spec:
  - PRD 3 (refs/circuit-prds/v1/prd3_report_output_format_severity_taxonomy.md),
    §Error Category: "one of 7 inferential error classes: Measurement, DGP
    (Data Generating Process), Causality, Size and Variance, Missing Data,
    Outliers, Data Visualization. (Stored/wire enum values: `measurement`,
    `dgp`, `causality`, `size_and_variance`, `missing_data`, `outliers`,
    `data_visualization`.)"
  - PRD 5 (prd5_prose_reviewers.md) names the three prose-native reviewers
    "Measurement, DGP (Data Generating Process), and Causality."
  - PRD 6 (prd6_computation_reviewers.md) is the sibling spec for the
    computation-native reviewers, one of which is Size and Variance.

Governing issue: #87 ("Rename reviewers to friendly product names (DGP /
Causality / Size and Variance)"). Its rename table maps the old internal
categories to the new ones:

    selection_bias              -> DGP (Data Generating Process)
    correlation_causation       -> Causality
    small_sample_high_variance  -> Size and Variance

and explains why this isn't prompt-only: it touches (1) `ReviewerCategory`
in `app/models/output.py` + the `reviewer_category` enum in
`app/db/schema.sql`, (2) `report_html._category_label`'s user-facing display
(a naive `.replace("_", " ").title()` would print "Dgp" / "Size And
Variance", not the PRD 3 display strings), and (3) each reviewer's
self-name and `## Out of Scope` cross-references.

Per the SDET independence rule, these tests are derived from PRD 3/5/6 and
issue #87 only, never from any PR's description or rationale. Cross-file
enum sync (Python vs. schema.sql) is already covered by
`test_enum_sync.py`; the tests here instead pin the literal wire values and
display strings against the spec/issue text itself, which a
self-consistent-but-wrong rename (e.g. both sides renamed to
"data_generating_process") would not catch.
"""
from __future__ import annotations

import pytest

from app.models.output import ReviewerCategory
from app.report_html import _category_label
from app.reviewers import build_reviewer_registry

_REGISTRY = build_reviewer_registry()

# PRD 3 §Error Category's exact 7-category list, in its stated order.
_PRD3_CATEGORIES = [
    ("measurement", "Measurement"),
    ("dgp", "DGP (Data Generating Process)"),
    ("causality", "Causality"),
    ("size_and_variance", "Size and Variance"),
    ("missing_data", "Missing Data"),
    ("outliers", "Outliers"),
    ("data_visualization", "Data Visualization"),
]

# Issue #87's rename table: old internal category -> new one.
_RETIRED_CATEGORY_VALUES = {
    "selection_bias",
    "correlation_causation",
    "small_sample_high_variance",
}


def test_reviewer_category_wire_values_match_prd3_exactly():
    """PRD 3: the stored/wire enum values are exactly `measurement`, `dgp`,
    `causality`, `size_and_variance`, `missing_data`, `outliers`,
    `data_visualization` — no more, no fewer."""
    expected = {value for value, _label in _PRD3_CATEGORIES}
    actual = {member.value for member in ReviewerCategory}
    assert actual == expected, (
        f"ReviewerCategory wire values {sorted(actual)} do not match PRD 3's "
        f"canonical 7-category list {sorted(expected)}"
    )


def test_retired_pre_rename_category_values_are_gone():
    """Issue #87's rename table retires `selection_bias`,
    `correlation_causation`, and `small_sample_high_variance` in favor of
    `dgp`, `causality`, `size_and_variance`. A rename that added the new
    values as aliases without removing the old ones would still pass a
    naive 'new values are present' check, so this asserts their absence
    directly."""
    actual = {member.value for member in ReviewerCategory}
    leaked = actual & _RETIRED_CATEGORY_VALUES
    assert not leaked, f"pre-rename category values are still present: {leaked}"


@pytest.mark.parametrize("value,expected_label", _PRD3_CATEGORIES, ids=[v for v, _ in _PRD3_CATEGORIES])
def test_report_html_category_label_matches_prd3_display_name(value, expected_label):
    """PRD 3's display names are not a mechanical title-case of the wire
    value: naive `.replace('_', ' ').title()` would render `dgp` as "Dgp"
    and `size_and_variance` as "Size And Variance" (capital "And"), neither
    of which is the PRD 3 / issue #87 ratified display string."""
    assert _category_label(value) == expected_label


def test_build_reviewer_registry_uses_renamed_categories_as_keys():
    """The dispatcher only ever looks up reviewers by `ReviewerCategory`
    member (`app/reviewers/__init__.py::build_reviewer_registry`), so the
    registry's key set must be exactly the renamed `ReviewerCategory`
    members — old-name keys would silently orphan the dgp/causality/
    size_and_variance reviewers from dispatch."""
    assert set(_REGISTRY.keys()) == set(ReviewerCategory)
    assert ReviewerCategory.dgp in _REGISTRY
    assert ReviewerCategory.causality in _REGISTRY
    assert ReviewerCategory.size_and_variance in _REGISTRY


@pytest.mark.parametrize(
    "category,ratified_self_name",
    [
        (ReviewerCategory.dgp, "DGP"),
        (ReviewerCategory.causality, "Causality"),
        (ReviewerCategory.size_and_variance, "Size and Variance"),
    ],
    ids=["dgp", "causality", "size_and_variance"],
)
def test_renamed_reviewers_self_identify_with_the_ratified_short_name(category, ratified_self_name):
    """Issue #87 ratifies the three product names exactly as 'DGP' /
    'Causality' / 'Size and Variance' (the short roster form; the
    parenthetical 'DGP (Data Generating Process)' expansion is display-only,
    per PRD 3). Each renamed reviewer's own 'You are the X Reviewer.'
    self-identification must use that exact short name, not a variant
    casing or the old pre-rename name."""
    prompt = _REGISTRY[category].system_prompt
    assert f"You are the {ratified_self_name} Reviewer." in prompt
