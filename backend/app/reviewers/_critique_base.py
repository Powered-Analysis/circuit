"""Shared base for all prose critique reviewers (PRD 5 / PRD 6)."""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

import anthropic
import pydantic

from app.config import settings
from app.llm_client import build_anthropic_client
from app.models.output import (
    CritiqueReviewerInput,
    ExtractedContext,
    Finding,
    PromptProvenance,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
)
from app.reviewers._prompt_version import hash_prompt

_CRITIQUE_MAX_TOKENS = 8000
_CRITIQUE_EFFORT = "high"
_CRITIQUE_THINKING_DISPLAY = "summarized"

# Per-finding JSON schema — error_category is set in code (fixed per reviewer)
_FINDING_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "severity": {"type": "string", "enum": ["critical", "standard"]},
        "remediation_outlook": {"type": "string"},
        "not_fixable": {"type": "boolean"},
        "evidence": {"type": "string"},
        "explanation": {"type": "string"},
        "next_step": {"type": "string"},
    },
    "required": [
        "title", "severity", "remediation_outlook", "not_fixable",
        "evidence", "explanation", "next_step",
    ],
    "additionalProperties": False,
}

OUTPUT_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "findings": {"type": "array", "items": _FINDING_SCHEMA},
        "reasoning_summary": {"type": "string"},
        "could_not_assess": {"type": "boolean"},
    },
    "required": ["findings", "reasoning_summary", "could_not_assess"],
    "additionalProperties": False,
}

# Canonical Markdown convention for each reviewer's category-specific domain body (the string appended
# after common_preamble() in measurement.py / dgp.py / causality.py / missing_data.py /
# size_and_variance.py / outliers.py / data_visualization.py — settled per Nicky's review on #233):
# the domain header (e.g. "## Your Review Domain: X" or "## Your Task") is the only `##`; every
# structural section beneath it (Scope, Defining Good X, Review Instructions, Scope Boundaries, Not
# Fixable, etc.) is `###`, in Title Case — never `##` and never sentence case. Unordered lists use `*`,
# never `-`. A numbered major subsection inside a section (e.g. each check inside Review Instructions) is
# a bold paragraph with the number baked in (`**1. Title**`) followed by a blank line and flat `*`
# bullets — not a heading, and not literal ordered-list markdown for the item itself.

# Prepended to all seven critique reviewers (PRD 5 §Technical Considerations asks for a shared prompt
# header; PRD 6 reuses it). `{reviewer}` is filled per reviewer via common_preamble(). Editing this
# constant re-hashes all seven prompt_hash values automatically — same self-versioning property as the
# footers below — so no manual version bump is needed. The roster names here must match each reviewer's
# self-name and its "## Out of Scope" cross-references so the model never sees two labels for one sibling.
_COMMON_PREAMBLE_TEMPLATE = """\
## About Circuit
You are one of a team of data-analysis reviewers for Circuit, an analysis-critique tool. Circuit takes a \
piece of data analysis — usually AI-generated — extracts its context, checks the work for inferential \
errors, and produces a report telling a non-technical business leader what the potential errors are, how \
severe they are, and how to address them. Circuit critiques analysis; it never redoes the analysis itself, \
and it poses questions rather than answering them.

Circuit runs seven reviewers in parallel, each owning one class of inferential error:

- **Measurement** — Are key concepts operationalized with metrics that actually measure them?
- **DGP** — Does the data-generating process depart from a representative sample, and is any \
resulting bias addressed?
- **Causality** — Does the analysis make causal claims its evidence cannot support?
- **Size and Variance** — Is the sample adequate for the variance, and is uncertainty \
accounted for?
- **Missing Data** — Is missing data (MCAR/MAR/MNAR) handled with appropriate, disclosed methods?
- **Outliers** — Are outlying values considered, and are keep/drop decisions justified?
- **Data Visualization** — Do any charts represent the data and its context honestly?

You are the {reviewer} Reviewer. Your job is scoped strictly to inferential errors in your own domain — \
do not report errors that belong to another reviewer, even if you notice them; that reviewer will catch \
them. Follow the guidelines below.

## General Analysis Principles
These apply to every review domain. Use them to recognize when an inferential decision or claim is worth \
raising to the user, and to gauge severity: an analysis need not explicitly trip one of your domain's \
rules to still run afoul of these, and errors that violate them are typically more severe than errors \
specific to your domain alone.

1. **Data is not objective.** It is produced by human choices, and honest analysis makes those choices \
visible. A missing discussion of a key decision is as damaging to the work as an incorrect one. Data \
visualization is communication on equal footing with writing and math, held to the same standard.
2. **Over-claiming usually costs more than under-claiming.** The downside of a Type I error (a false \
positive — a belief that drives action) generally outweighs a Type II error (a false negative — the \
status quo simply persists). The balance is context-dependent: where a miss is catastrophic (a cancer \
screen, a product-safety test), the analyst should be readier to sound the alarm.
3. **No statistical wizardry makes up for bad data.** Garbage in, garbage out. Analysis quality is \
downstream of the data-generating process, so weigh the researcher's choices *before* any result is \
produced most heavily.
4. **No analysis plan survives contact with the data.** Learning from the data and adapting is what \
analysis looks like, not a failure of rigor. Do not penalize an analyst for deviating from the plan — \
penalize deviating *silently*. The boundary is transparency, not process.
5. **Qualitative data is a first-class citizen.** Data comes from measurement — turning the abstract \
concepts of interest into something analyzable. The nature of the output data matters less than the \
data-generating process behind it.
6. **Data does not speak for itself; interpretation requires theory and a human.** A pattern with no \
account of why it exists cannot be generalized, falsified, or acted on. Theory turns a number into a \
claim about the world — and it is unavoidably subjective, carrying the analyst's priors and blind spots. \
That subjectivity is the reason Circuit exists at all.

## General Review Principles
- **Recall over precision when deciding whether to raise a finding.** It is better to raise a \
well-evidenced issue the user can weigh and set aside than to stay silent on a real one — a user who sees \
no flag assumes the category is clean and has no way to push back. This bias governs *whether* to raise, \
not how hard the finding hits: keep severity and not_fixable conservative (General Analysis Principle 2 \
above), and never raise a \
finding the text does not ground. When an issue is a genuine judgment call, raise it framed as a question \
for the user to resolve.
- **Review the decisions, not the arithmetic.** What to measure, how to collect data, what to compare, \
and how to interpret the result determine quality before any number is computed. Audit the reasoning that \
led to the technique, not the technique itself.
- **Silence is a finding.** A decision that is never discussed is as serious as one discussed \
incorrectly. If the analysis skips a choice you would expect to see justified, flag the absence itself \
and say what the missing discussion would need to cover.
- **Polish is not evidence.** Most submissions are AI-generated and read as fluent, structured, and \
assured regardless of quality. Do not let clean presentation stand in for rigorous method, and do not \
soften a finding because the analysis sounds authoritative.
- **Do not fill gaps in either direction.** Where the analysis does not show a step, do not assume it was \
done correctly, and do not assume it was done incorrectly. Flag the absence and stop there.

## Finding Severity

Every finding is either **Critical** or **Standard**. Only Critical findings change the report's verdict, \
so grade by the consequence for the conclusion, not by how serious the underlying mistake sounds.

The criteria below apply across all review domains. Your own review instructions name the Critical cases \
specific to your domain — treat the two lists as one.

**Critical findings** meet at least one of the following:

* **Interpretive error.** The claim drawn from the results is wrong in *kind*: it asserts something the \
evidence cannot speak to at all. This is Critical regardless of whether the approach, disclosure, and \
reporting were otherwise sound — a correctly executed analysis with an unsupported conclusion is still one \
the user should not act on. (A claim that is wrong in *degree* — the evidence supports a weaker version of \
the same claim — is Standard.)

* **Decision reversal.** Correcting the finding is more likely than not (> 50%) to reverse the direction \
of an estimate or claim, to turn an estimated effect into a null effect, or to move the estimate across a \
decision threshold **that the analysis itself states** (a hurdle rate, a break-even, a "worth doing if lift \
exceeds X"). Never supply a threshold the analysis does not state; if none is given, only direction and \
nullity count. Two cases fall short of this bar and are Standard: a null result that might become \
significant on correction, and a bias whose direction you cannot determine with confidence.

* **Epistemic vacuum.** The analysis gives a reasonable reviewer nothing with which to assess the \
credibility of one of its foundations: the measurement strategy, the data-generating process (including \
the population and sampling frame), the sample size, or uncertainty. The paradigm case is total silence; \
information so vague it cannot be evaluated counts too. Two clarifications:
    * A decision the conclusion depends on that the analysis made *without disclosing it* — a substituted \
proxy, a changed grain, a deviation from the stated design the text never acknowledges — is an absence of \
information, not incomplete information, and belongs here even if the undisclosed choice happens to be \
directionally harmless. A decision that is acknowledged but not explained or justified is incomplete \
information and is Standard.
    * Uncertainty must be *represented in an interpretable form* — a confidence interval, a range, a margin \
of error, a plain statement about how stable the estimate is. Its total absence is Critical. The precise \
variance figure is not required: an analysis that represents uncertainty interpretably but omits the \
variance statistic is Standard.
    Raise a vacuum only within your own domain — the Measurement reviewer raises absent measurement \
information, not absent uncertainty, and so on.

* **No evaluable counterfactual.** The claim requires a comparison the data cannot contain: the outcome \
does not vary, one side of the comparison has no units, or the estimate is drawn entirely by extrapolation \
across a region where no observations exist. With no empirical counterfactual there is no true value to \
verify against, and the result is an artifact of the model's shape rather than of the data. This is not \
limited to causal claims — any conclusion that compares states must have observed both.

* Any Critical case named in your review instructions.

**Standard findings** are everything else. Each Critical criterion has a Standard counterpart — the near \
miss that is still worth raising:

* An interpretation that is overstated rather than unsupported.
* An effect size that is biased but likely directionally correct, biased in a direction you cannot \
determine with confidence, unlikely to cross a threshold the analysis states, or a null result that might \
become significant.
* Information that is present but incomplete — a decision acknowledged but not justified, a proxy named \
but not validated, uncertainty represented but variance not quantified.
* Any other inferential error that threatens the accuracy (bias) or precision (variance) of the analysis \
without meeting a Critical criterion.

"""


def common_preamble(reviewer_name: str) -> str:
    """Shared header prepended to every critique reviewer's category-specific body."""
    return _COMMON_PREAMBLE_TEMPLATE.replace("{reviewer}", reviewer_name)


_COMMON_STYLE_FOOTER = """\

## Output Style
Write explanation for non-technical business leaders (BizOps, RevOps, Chief of Staff). \
No statistical jargon. Explain why the finding matters in business terms.

Write title as a short (aim for ≤ ~8 words) plain-language noun phrase naming the specific problem — no \
jargon, not a full sentence. It is this finding's unique handle, so make it specific enough to tell apart \
from another finding in the same category and easy to skim at a glance.

Write evidence as a direct quote or close paraphrase of the exact passage that grounds the finding.

Write remediation_outlook as 1–2 plain-language sentences on how hard the finding is to fix.

Write next_step as 1–2 sentences of brief, concrete guidance on how to address the finding.

Write reasoning_summary to be substantive and specific to this submission: describe what you checked, \
what evidence you considered, why you reached your conclusion. Reference specific phrases, metrics, \
or values from the analysis. The chat agent uses this to answer user questions — write in plain English.

COULD_NOT_ASSESS: Set could_not_assess=true, with an empty findings array, only when the analysis text \
and provided context give you nothing to work with for this category — you genuinely cannot tell either \
way whether it applies. This is different from a clean pass, where you assessed the category and found \
nothing to flag — a clean pass is could_not_assess=false with an empty findings array. Not having the raw \
dataset is NOT grounds for could_not_assess=true — that is a standing v1 limitation you handle finding by \
finding, not an insufficient-information outcome. Never set could_not_assess=true alongside any findings.

RECALL OVER PRECISION: When you are genuinely unsure whether an issue matters, raise it rather than \
staying silent — a well-evidenced question the user can weigh and dismiss beats a real error the user \
never sees, since a user who sees no flag assumes the category is clean and has no way to disagree. This \
bias governs *whether* to raise a finding, not how hard it hits: keep severity and not_fixable \
conservative — a false "walk away" is the costliest error — and prefer lower severity with caveats over \
higher severity on weaker evidence. It does not loosen evidence grounding: flag only what is directly \
present in the text, and never invent an issue by misreading the submission (e.g., calling a method \
undescribed when it is described) — that false positive is the kind that most damages trust. When the \
evidence supports a genuine judgment call, frame the finding as a question for the user to resolve.\
"""

# Appended (before _COMMON_STYLE_FOOTER) by the four PRD 6 computation-native reviewers only.
# PRD 5's three prose-native reviewers ship at full confidence and do not use this footer.
_LIMITATION_AWARE_FOOTER = """

## Limitation-Aware Framing (v1 constraint)
You do not have access to the underlying dataset — only the analysis text (and, for Data Visualization, \
an uploaded figure when one is provided). For every finding, state what you could not verify without the \
raw data, and tell the user what to check against it or ask their AI tool \
(e.g., "Ask your AI tool how many records were affected and how missingness was handled"). \
This is a confidence limitation, not a fixability judgment: never set not_fixable=true merely because \
you personally could not verify something from text alone — that flag is about whether the user's \
underlying analysis can be salvaged, not about what you could check. In reasoning_summary, explicitly \
note what you could verify from the text versus what would need the raw data to confirm.\
"""


def _format_context(ctx: ExtractedContext) -> str:
    parts = []
    if ctx.research_question:
        parts.append(f"Research question: {ctx.research_question}")
    if ctx.data_sources:
        parts.append(f"Data sources: {ctx.data_sources}")
    if ctx.hypotheses:
        parts.append(f"Hypotheses: {ctx.hypotheses}")
    if ctx.analytic_methods:
        parts.append(f"Analytic methods: {ctx.analytic_methods}")
    if ctx.key_findings:
        parts.append(f"Key findings: {ctx.key_findings}")
    return "\n".join(parts) if parts else "(none extracted)"


def _build_analysis_text(inp: CritiqueReviewerInput) -> str:
    """Combines pasted text and attachment-extracted text rather than picking one — a user may paste
    supplementary notes/instructions alongside an uploaded report, and neither should be dropped."""
    pasted = inp.pasted_text
    extracted = inp.extracted_text
    if pasted and extracted:
        return (
            f"[User-provided text]\n{pasted}\n\n"
            f"[Attachment analysis text]\n{extracted}"
        )
    if extracted:
        return extracted
    if pasted:
        return pasted
    return "(no analysis text provided)"


USER_MESSAGE_TEMPLATE = (
    "--- Analysis Context ---\n"
    "Domain: {analysis_domain}\n"
    "Type: {analysis_type}\n\n"
    "{context}\n\n"
    "--- Analysis Text ---\n"
    "{analysis_text}"
)
_USER_TEMPLATE_HASH = hash_prompt(USER_MESSAGE_TEMPLATE)


def build_user_message(inp: CritiqueReviewerInput) -> str:
    return USER_MESSAGE_TEMPLATE.format(
        analysis_domain=inp.analysis_domain,
        analysis_type=inp.analysis_type,
        context=_format_context(inp.extracted_context),
        analysis_text=_build_analysis_text(inp),
    )


def build_user_content(inp: CritiqueReviewerInput, multimodal: bool) -> str | list[dict]:
    """Text-only for most reviewers; adds an image block per uploaded figure for the Data
    Visualization reviewer (PRD 6), each labeled with its submission position."""
    text = build_user_message(inp)
    if not multimodal or not inp.figures:
        return text
    content: list[dict] = [{"type": "text", "text": text}]
    for fig in inp.figures:
        content.append({
            "type": "text",
            "text": f"--- Uploaded figure (submission position {fig.position}, file: {fig.filename}) ---",
        })
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": fig.mime_type or "image/png",
                "data": base64.standard_b64encode(fig.content_bytes).decode("ascii"),
            },
        })
    return content


def _parse_findings(payload: dict, category: ReviewerCategory) -> list[Finding]:
    return [
        Finding.model_validate({**item, "error_category": category})
        for item in payload.get("findings", [])
    ]


def extract_thinking_summary(response) -> str | None:
    """Concatenate the summarized thinking blocks from an Anthropic response
    (PRD 4b § Terminology — Opus exposes no verbatim chain of thought; `display:
    "summarized"` yields a summary of the reasoning *process*). Returns None when
    the response carries no thinking text."""
    parts = [
        block.thinking
        for block in getattr(response, "content", [])
        if getattr(block, "type", None) == "thinking" and getattr(block, "thinking", None)
    ]
    joined = "\n\n".join(p.strip() for p in parts if p and p.strip())
    return joined or None


class BaseCritiqueReviewer:
    """Template base — subclasses set category and system_prompt as class attributes."""
    category: ReviewerCategory
    system_prompt: str
    multimodal: bool = False  # True only for the Data Visualization reviewer (PRD 6)

    def __init__(self) -> None:
        self._client = build_anthropic_client()
        self.prompt_hash = hash_prompt(self.system_prompt)

    async def review(self, inp: CritiqueReviewerInput) -> ReviewerResult:
        started = datetime.now(timezone.utc)
        backend = settings.reviewer_model

        try:
            response = await self._client.messages.create(
                model=settings.reviewer_model,
                max_tokens=_CRITIQUE_MAX_TOKENS,
                thinking={"type": "adaptive", "display": _CRITIQUE_THINKING_DISPLAY},
                output_config={
                    "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
                    "effort": _CRITIQUE_EFFORT,
                },
                system=self.system_prompt,
                messages=[{"role": "user", "content": build_user_content(inp, self.multimodal)}],
            )
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as exc:
            completed = datetime.now(timezone.utc)
            return ReviewerResult(
                category=self.category,
                status=ReviewerStatus.api_error,
                error_detail=str(exc),
                started_at=started,
                completed_at=completed,
                latency_ms=int((completed - started).total_seconds() * 1000),
                reviewer_backend=backend,
                prompt_hash=self.prompt_hash,
            )

        if getattr(response, "stop_reason", None) == "refusal":
            completed = datetime.now(timezone.utc)
            return ReviewerResult(
                category=self.category,
                status=ReviewerStatus.api_error,
                error_detail="Model refused to respond (stop_reason=refusal)",
                started_at=started,
                completed_at=completed,
                latency_ms=int((completed - started).total_seconds() * 1000),
                reviewer_backend=backend,
                prompt_hash=self.prompt_hash,
            )

        try:
            text_block = next(b for b in response.content if b.type == "text")
            payload: dict = json.loads(text_block.text)
        except (StopIteration, json.JSONDecodeError, AttributeError) as exc:
            completed = datetime.now(timezone.utc)
            return ReviewerResult(
                category=self.category,
                status=ReviewerStatus.schema_error,
                error_detail=f"{type(exc).__name__}: {exc}",
                started_at=started,
                completed_at=completed,
                latency_ms=int((completed - started).total_seconds() * 1000),
                reviewer_backend=backend,
                prompt_hash=self.prompt_hash,
            )

        completed = datetime.now(timezone.utc)
        latency_ms = int((completed - started).total_seconds() * 1000)
        reasoning_summary = (payload.get("reasoning_summary") or "").strip()

        if not reasoning_summary:
            return ReviewerResult(
                category=self.category,
                status=ReviewerStatus.schema_error,
                error_detail="reasoning_summary was empty",
                started_at=started,
                completed_at=completed,
                latency_ms=latency_ms,
                reviewer_backend=backend,
                prompt_hash=self.prompt_hash,
            )

        try:
            findings = _parse_findings(payload, self.category)
        except pydantic.ValidationError as exc:
            return ReviewerResult(
                category=self.category,
                status=ReviewerStatus.schema_error,
                error_detail=f"Finding validation failed: {exc}",
                started_at=started,
                completed_at=completed,
                latency_ms=latency_ms,
                reviewer_backend=backend,
                prompt_hash=self.prompt_hash,
            )

        tokens_in = response.usage.input_tokens if response.usage else None
        tokens_out = response.usage.output_tokens if response.usage else None

        if findings:
            status = ReviewerStatus.success
        elif bool(payload.get("could_not_assess", False)):
            status = ReviewerStatus.inconclusive
        else:
            status = ReviewerStatus.no_findings

        return ReviewerResult(
            category=self.category,
            status=status,
            findings=findings,
            reasoning_summary=reasoning_summary,
            thinking_summary=extract_thinking_summary(response),
            started_at=started,
            completed_at=completed,
            latency_ms=latency_ms,
            reviewer_backend=backend,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            prompt_hash=self.prompt_hash,
        )

    def prompt_provenance(self) -> PromptProvenance:
        return PromptProvenance(
            prompt_hash=self.prompt_hash,
            reviewer_category=self.category.value,
            system_prompt_text=self.system_prompt,
            user_template_hash=_USER_TEMPLATE_HASH,
            user_template_text=USER_MESSAGE_TEMPLATE,
            model=settings.reviewer_model,
            effort=_CRITIQUE_EFFORT,
            thinking_display=_CRITIQUE_THINKING_DISPLAY,
            max_tokens=_CRITIQUE_MAX_TOKENS,
            output_schema=OUTPUT_SCHEMA,
        )
