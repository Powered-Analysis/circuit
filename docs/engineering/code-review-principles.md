# Code review principles

A working distillation of general code-review practice, adapted for this repo's actual shape: an AI engineer opens PRs, a single human (Nicky) reviews them inside one bounded hour a day. Every rule below is calibrated to that constraint, not to a multi-reviewer team. Cited by `senior-engineer.md` (author side) and `lgtm-reviewer.md` (pre-submission reviewer side).

## Why this document exists

A code review is only as good as the shared expectations behind it. Most review pain doesn't come from bad code — it comes from ambiguity: unclear what's blocking vs. cosmetic, unclear what response time is reasonable, unclear whether a comment even requires action. This doc removes that ambiguity for one specific reviewer/author pair so neither side has to reconstruct it from first principles every cycle.

## Author-side prep (before a PR is opened)

A PR earns a fast review by doing the reviewer's obvious work in advance:

- **Right-size it.** One conceptual change, reviewable in 15-20 minutes. If a change needs more than that to explain, it's two PRs, not one big description. See the right-sizing rubric in `docs/team/operating-agreement.md`.
- **Title states the what; description states the why.** The title is imperative and literal ("Add rate-limit check to submission endpoint"), not cute. The description is written for a reader who did not watch the change happen — plain language, jargon defined inline, since Nicky reviews as a technical-but-not-full-time-SWE stakeholder here, not as a peer engineer who shares context.
- **Self-review the diff before asking for review.** Catch the things a reviewer would flag as obvious — leftover debug output, dead code, an abandoned TODO, a half-renamed variable — before spending the reviewer's attention on them. These are cheap for the author to catch and expensive for a reviewer to have to point out.
- **Never bundle a secret, credential, or real user data into a diff.** If one slips in, treat it as compromised even after removal — rotate it — because history retains it. This is an automatic block, not a nitpick, and no PR carrying one should reach human review.
- **Preserve the safety net.** Don't touch test files, don't weaken an assertion to make a suite pass, and don't let a change land with the existing suite red. A PR that quietly narrows coverage is worse than one that's merely incomplete.
- **Annotate your own blind spots.** At the two or three spots in the diff where a reviewer will most likely stop and wonder "why this way," leave an inline comment answering it before they have to ask. This is what actually shortens review time — not padding the description, but preempting the specific questions this diff will raise.

## Reviewer-side conduct

Three qualities separate a comment worth reading from one that just adds friction: it is **objective**, **specific**, and **points at a concrete outcome**.

- **Objective.** A comment should trace back to something outside the reviewer's personal taste — a stated requirement, an existing convention, a measurable cost (latency, complexity, duplicated logic). "I would have done this differently" is not a review comment; it's a diary entry. Before posting a suggestion, ask why it's actually better — if the honest answer is "no reason, just preference,” drop it, or move it to a separate idea instead of blocking this PR on it. Preference-driven pushback that isn't backed by a rule or a measurable cost has no standing to block.
- **Specific.** Point at the exact line, quote the exact identifier, and say plainly whether anything needs to change or whether the comment is FYI-only. A vague comment doesn't save reviewer effort — it just relocates the effort onto the author, who now has to reverse-engineer what was meant.
- **Focused on an outcome.** A good ask names three things: what to do (an actual verb — rename, extract, invert, remove), why (the concrete cost of leaving it as-is), and what "done" looks like. A comment that only describes a problem without implying a next step reads as complaining, not reviewing.

Tone matters independent of content. Disagreement is fine; contempt is not. A comment can be firm about a blocking defect while still being addressed to the code, not the author. When something in a diff is genuinely well done — a clean abstraction, a gnarly edge case handled correctly — say so specifically; don't let review only ever be corrective.

## Blocking vs. nit — the taxonomy

Every review comment falls into exactly one of these tiers. State the tier inline (a `needs-change:`, `align:`, `levelup:`, or `nit:` prefix, or the PR-review equivalent) so the author never has to guess whether something is optional:

| Tier | Meaning | Blocks merge? |
|---|---|---|
| **`needs-change`** | Wrong behavior, missing acceptance criterion, broken test, a real security or data-exposure risk, or a regression. | Yes, always. |
| **`align`** | Technically works, but deviates from an established convention in this repo (thin-repo pattern, enum sync with `output.py`, additive-only migrations, `interface.py` boundaries, etc.). | Yes — conventions exist so future diffs stay legible; drifting from them compounds. |
| **`levelup`** | A real improvement that isn't required for this PR to be correct or in-scope. | No — capture it as a follow-up idea, don't stall the merge on it. |
| **`nit`** | Purely subjective: naming taste, formatting, phrasing. | No, never. If it's worth raising at all, label it a nit explicitly so it can be ignored without guilt. |

The operative discipline is negative: a `nit` must never be allowed to hold up an approval, and an `align` or `needs-change` must never be waved through silently just to avoid a round-trip. Mixing tiers into one undifferentiated pile of comments is how a single real defect gets lost among six cosmetic ones.

## Feedback phrasing

When a comment does require a change, structure it in three parts:

1. **Request** — the concrete action, in one sentence.
2. **Rationale** — why it matters, ideally pointing at a convention, a PRD section, or a measurable cost rather than intuition.
3. **Result** — what "resolved" looks like, concretely enough that neither side has to guess when the thread is closed.

Example: *"Move this validation into Gate 1 (request). The other size/count checks already live there, and splitting validation across two phases means a future limit change only gets applied in one place (rationale). Once it's in `models/input.py` alongside the existing limits, this is done (result)."*

Before posting any suggestion that isn't a strict correctness fix, pause and ask: is this actually necessary, or just a different valid way to do it? If it's the latter, either drop it or explicitly mark it non-blocking. Suggesting an alternative implementation with no stated reason is the single most common source of review churn — it forces the author to reverse-engineer a rationale that was never provided.

When a genuine disagreement surfaces — the reviewer and author each think their approach is correct — resolve it as a discussion, not a standoff: state both rationales plainly, look for a version that satisfies both concerns, and if no synthesis exists, say so and let the more conservative option win by default rather than looping on it. Given this project's cadence, an unresolved disagreement should never be allowed to stall a PR past the next daily review cycle — flag it `needs-nicky` per the operating agreement and move to the next issue rather than block the pipeline on a debate.

## Review SLAs, calibrated to this team's actual cadence

Generic SLA advice assumes a multi-person team reviewing continuously through the day. This repo doesn't have that shape, so the numbers are different:

- **Author (the engineer) response to review feedback:** same cycle, immediately upon a review being submitted — the revise workflow exists specifically so a comment doesn't sit unanswered.
- **Reviewer (Nicky) response to an open PR:** within 24 hours, once per day, inside the daily hour. Silence beyond that is a real signal, not neutral — the operating agreement treats a stale, unreviewed PR as the pipeline's rate-limiting step and halts new work rather than stacking PRs behind it.
- **Every comment gets an answer.** Either a code change, or an explicit reply saying why not. A comment marked resolved with no visible response is treated as a process failure, not a completed review — silent dismissal breaks the trust that makes review worth doing at all.
- **A PR is not "stuck" just because it's waiting.** With one reviewer on a bounded daily hour, queue time is expected and budgeted for; what should never happen is a PR waiting because nobody knows whose turn it is to act. The revision contract exists to make that always unambiguous.

## Exceptions and emergencies

Speed pressure is when review discipline erodes fastest — and when a mistake is most expensive. If a situation seems to justify skipping review or merging around a blocking finding entirely, that is itself a decision only Nicky can make: flag it `needs-nicky` with the specific tradeoff stated, rather than assuming urgency implies permission. There is no standing emergency bypass for this pipeline; every merge goes through the same door.

## What "done" looks like for a review

A review is complete when every comment is in exactly one tier, every `needs-change`/`align` comment has a matching code change or an explicit accepted rationale, the existing test suite is green, and the PR description accurately reflects what actually shipped (not what was originally planned). A review that ends with unresolved ambiguity about any of those four things isn't finished — it's abandoned.
