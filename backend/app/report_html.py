"""Pre-rendered report HTML for Supabase Storage (PRD 9b / XC-10).

This is a minimal, self-contained recovery snapshot of an `AssembledReport` —
NOT the interactive web UI (that's PRD 10 / frontend cycles C12-C13). No
external CSS/JS/fonts, and every dynamic string is escaped since the content
originates from user-submitted analysis text.
"""
from __future__ import annotations

import html

from app.models.output import AssembledReport, Finding, ReviewNotice, Severity, UnavailableCategory, Verdict

_STYLE = """
body { font-family: -apple-system, BlinkMacSystemFont, Segoe UI, Arial, sans-serif; max-width: 800px; margin: 2rem auto; padding: 0 1rem; color: #1a1a1a; line-height: 1.5; }
h1 { font-size: 1.4rem; }
h2 { font-size: 1.15rem; border-bottom: 1px solid #ddd; padding-bottom: 0.25rem; margin-top: 2rem; }
.meta { color: #555; margin-bottom: 1.5rem; }
.finding { border: 1px solid #ddd; border-radius: 6px; padding: 0.75rem 1rem; margin-bottom: 0.75rem; }
.finding.critical { border-left: 4px solid #b3261e; }
.finding.standard { border-left: 4px solid #8a6d00; }
.finding .label { font-weight: 600; }
.finding .title { font-weight: 600; margin-bottom: 2px; }
.cat-badge { display: inline-block; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.05em; color: #555; background: #f0f0f0; border-radius: 3px; padding: 1px 6px; margin-bottom: 4px; }
.review-notice { border: 1px solid #b6d4e3; background: #eaf3fa; color: #1a4b6b; border-radius: 6px; padding: 0.75rem 1rem; margin-bottom: 1rem; }
.verdict-caveat { color: #8a6d00; font-weight: 600; margin-top: 4px; }
.disclaimer { font-style: italic; color: #555; margin-top: 1rem; }
.empty { color: #777; }
"""

# Canonical copy (PRD 4a Step 2a) — the model emits only the enum value; this is
# the sole place user-facing text is authored, mirroring the rejection_type pattern.
_REVIEW_NOTICE_COPY: dict[ReviewNotice, str] = {
    ReviewNotice.english_portion_only: (
        "Only the English portion of this submission was reviewed. Circuit reviews analyses in "
        "English only, so content in other languages was set aside and isn't reflected in these "
        "findings."
    ),
}


def _finding_html(f: Finding) -> str:
    severity_class = html.escape(f.severity.value)
    not_fixable_suffix = " · not fixable" if f.not_fixable else ""
    category_badge = _category_label(f.error_category.value)
    return f"""<div class="finding {severity_class}">
<div class="cat-badge">{category_badge}</div>
<div class="title">{html.escape(f.title)}</div>
<div class="label">{html.escape(f.severity.value.capitalize())}{not_fixable_suffix} — {html.escape(f.remediation_outlook)}</div>
<p><strong>Evidence:</strong> {html.escape(f.evidence)}</p>
<p><strong>Explanation:</strong> {html.escape(f.explanation)}</p>
<p><strong>Next step:</strong> {html.escape(f.next_step)}</p>
</div>"""


_CATEGORY_LABELS = {
    "dgp": "DGP (Data Generating Process)",
    "size_and_variance": "Size and Variance",
}


def _category_label(category: str) -> str:
    label = _CATEGORY_LABELS.get(category, category.replace("_", " ").title())
    return html.escape(label)


# PRD 3 §Report-Level Schema display labels — the stored/wire enum stays
# good_to_go/needs_revision/walk_away; this is presentation-only (issue #156).
_VERDICT_LABELS: dict[Verdict, str] = {
    Verdict.good_to_go: "Good to Go",
    Verdict.needs_revision: "Needs Revision",
    Verdict.walk_away: "Walk Away",
}


def _verdict_label(verdict: Verdict) -> str:
    label = _VERDICT_LABELS.get(verdict, verdict.value.replace("_", " ").title())
    return html.escape(label)


def _unavailable_item_html(u: UnavailableCategory) -> str:
    label = _category_label(u.category.value)
    reason = html.escape(u.reason)
    return f"<li>{label} — {reason}</li>"


def _verdict_caveat_html(unavailable_categories: list[UnavailableCategory]) -> str:
    """A lost reviewer lane can flip the verdict (issue #253), so call it out next to
    the verdict itself rather than leaving it discoverable only in the "Unavailable
    categories" section further down the page."""
    if not unavailable_categories:
        return ""
    n = len(unavailable_categories)
    category_word = "category" if n == 1 else "categories"
    names = ", ".join(_category_label(u.category.value) for u in unavailable_categories)
    return (
        f'<div class="verdict-caveat">{n} of 7 review {category_word} could not be completed '
        f"({names}) — the verdict above may not reflect those areas.</div>"
    )


def _review_notices_html(review_notices: list[ReviewNotice]) -> str:
    if not review_notices:
        return ""
    copy = "\n".join(f'<div class="review-notice">{html.escape(_REVIEW_NOTICE_COPY[n])}</div>' for n in review_notices)
    return copy


def render_report_html(report: AssembledReport) -> str:
    verdict = _verdict_label(report.verdict)
    finding_count = report.finding_count
    highest_severity = html.escape(report.highest_severity.value) if report.highest_severity else "None"
    disclaimer = html.escape(report.disclaimer)

    severity_tiers = [(Severity.critical, "Critical"), (Severity.standard, "Standard")]
    tier_sections: list[str] = []
    for severity, label in severity_tiers:
        tier_findings = [f for f in report.findings if f.severity == severity]
        if not tier_findings:
            continue
        findings_html = "\n".join(_finding_html(f) for f in tier_findings)
        tier_sections.append(f"<h2>{label} findings</h2>\n{findings_html}")

    # Findings are now grouped by severity tier, not category, so a category that ran
    # clean must be surfaced explicitly here — PRD 3 Per-Category Outcome States requires
    # the "No finding" state to never be silently omitted.
    no_finding_categories = [cat for cat, fs in report.findings_by_category.items() if not fs]
    no_findings_html = ""
    if no_finding_categories:
        items = "\n".join(f"<li>{_category_label(cat)}</li>" for cat in no_finding_categories)
        no_findings_html = f"<h2>Categories with no findings</h2>\n<ul>{items}</ul>"

    inconclusive_html = ""
    if report.inconclusive_categories:
        items = "\n".join(
            f"<li>{_category_label(c.value)}</li>" for c in report.inconclusive_categories
        )
        inconclusive_html = f"<h2>Inconclusive categories</h2>\n<ul>{items}</ul>"

    unavailable_html = ""
    if report.unavailable_categories:
        items = "\n".join(_unavailable_item_html(u) for u in report.unavailable_categories)
        unavailable_html = f"<h2>Unavailable categories</h2>\n<ul>{items}</ul>"

    request_id = html.escape(str(report.request_id))
    review_notices_html = _review_notices_html(report.review_notices)
    verdict_caveat_html = _verdict_caveat_html(report.unavailable_categories)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Circuit report {request_id}</title>
<style>{_STYLE}</style>
</head>
<body>
{review_notices_html}
<h1>Circuit review report</h1>
<div class="meta">
<div><strong>Verdict:</strong> {verdict}</div>
{verdict_caveat_html}
<div><strong>Findings:</strong> {finding_count}</div>
<div><strong>Highest severity:</strong> {highest_severity}</div>
</div>
<div class="disclaimer">{disclaimer}</div>
{"".join(tier_sections)}
{no_findings_html}
{inconclusive_html}
{unavailable_html}
</body>
</html>"""
