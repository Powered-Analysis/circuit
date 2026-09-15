"""
Verdict-adjacent unavailable-category caveat in the pre-rendered report HTML
— issue #253 / PR #257.

Governing issue: #253 ("Critique reviewers time out on ~80% of real
submissions; a lost lane can flip the verdict"). Its own "Suggested fix"
states the acceptance bar directly: "surface an unavailable lane in the
verdict card, not only under Category outcomes, because it can change the
verdict" — case 17's Size and Variance timeout is cited as the exact
scenario, where the only signal was "one line at the bottom of the report."

`render_report_html` (app/report_html.py) already had an "Unavailable
categories" section further down the page (PRD 3 Per-Category Outcome
States), which is what issue #253 calls "buried." PR #257 added a second,
verdict-adjacent surface (`_verdict_caveat_html`) with zero test file
touched in its own diff — this closes that gap.

`render_report_html` is a pure function over an `AssembledReport` — no
mocking needed, same convention as test_report_html_verdict_label.py.
"""
from __future__ import annotations

from uuid import uuid4

from app.models.output import AssembledReport, ReviewerCategory, UnavailableCategory, Verdict
from app.report_html import render_report_html


def _report(unavailable_categories: list[UnavailableCategory]) -> AssembledReport:
    return AssembledReport(
        request_id=uuid4(),
        session_id="session-1",
        verdict=Verdict.good_to_go,
        finding_count=0,
        highest_severity=None,
        findings=[],
        findings_by_category={},
        inconclusive_categories=[],
        unavailable_categories=unavailable_categories,
        permalink="/r/abc123",
    )


def test_no_unavailable_categories_renders_no_caveat():
    """A report where all seven reviewers completed must show no caveat at
    all next to the verdict — the caveat only exists to flag missing
    evidence, and a clean run has none to flag."""
    html_out = render_report_html(_report([]))

    assert "could not be completed" not in html_out
    assert '<div class="verdict-caveat">' not in html_out


def test_single_unavailable_category_caveat_is_singular_and_names_it():
    """Case 17 from issue #253: Size and Variance timed out on a memo where
    it would have drawn a Critical finding on its siblings. The caveat must
    name the exact category and use singular 'category' wording for a count
    of one, stated as N of 7."""
    html_out = render_report_html(
        _report([UnavailableCategory(category=ReviewerCategory.size_and_variance, reason="timeout")])
    )

    assert "1 of 7 review category could not be completed" in html_out
    assert "Size and Variance" in html_out
    assert "the verdict above may not reflect those areas" in html_out


def test_two_unavailable_categories_caveat_is_plural_and_names_both():
    """Issue #253 documents reports that lost two lanes at once (cases 12
    and 19) — the caveat must pluralize and name every lost category, not
    just the first."""
    html_out = render_report_html(
        _report(
            [
                UnavailableCategory(category=ReviewerCategory.measurement, reason="timeout"),
                UnavailableCategory(category=ReviewerCategory.causality, reason="api_error"),
            ]
        )
    )

    assert "2 of 7 review categories could not be completed" in html_out
    assert "Measurement" in html_out
    assert "Causality" in html_out


def test_caveat_appears_before_the_unavailable_categories_list_section():
    """Issue #253's complaint is specifically positional: the existing
    'Unavailable categories' list further down the page was already correct
    but 'buried' — the fix must put a caveat *next to the verdict*, i.e.
    earlier in the document than that list, not merely duplicate it in
    place."""
    html_out = render_report_html(
        _report([UnavailableCategory(category=ReviewerCategory.outliers, reason="timeout")])
    )

    caveat_index = html_out.index("could not be completed")
    verdict_index = html_out.index("<strong>Verdict:</strong>")
    list_section_index = html_out.index("<h2>Unavailable categories</h2>")

    assert verdict_index < caveat_index < list_section_index, (
        "the verdict caveat must render between the verdict itself and the "
        "existing (lower) 'Unavailable categories' list section"
    )
