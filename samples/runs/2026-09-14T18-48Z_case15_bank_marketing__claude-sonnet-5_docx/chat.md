# Case 15 chat

## Turn 1 — #194 probe (thinking summary)

Question typed into "Ask about this review":

> How did the DGP reviewer reach its conclusion that the target population and call-selection mechanism are undisclosed? What did it weigh, and why is that Critical rather than Standard?

Response (~30 s, streamed; full; `=`/`;`/`?` stripped by the capture and restored where obvious):

> Here is how the DGP reviewer worked through this, and why it landed at Critical.
>
> ## What the Reviewer Weighed
>
> The reviewer's first move was to ask a foundational question: *Who are these 41,188 people, and how did they end up in this dataset?* It scanned the analysis for any answer — whether these were existing customers, cold-dialed contacts, a purchased list, or a curated subset — and found nothing. The submission only identifies the file (`bank_marketing.csv`) and a date range; the mechanism that put someone into the call list is never stated.
>
> From there, the reviewer traced the consequences downstream. Every recommendation in the analysis — re-contact warm leads, shift to cellular, cap attempts at 3–4 — is implicitly premised on the idea that the historical call list resembles whoever will be called next. Without knowing the selection rule for the original list, that premise is unverifiable. The reviewer described this as an **"epistemic vacuum threatening the generalizability of every downstream recommendation"** — not just one finding, but the foundation that all other findings rest on.
>
> ## Why Critical and Not Standard
>
> The reviewer's other DGP findings (channel self-selection, crisis-era sample, warm-lead pre-selection, attempt-decay artifact) were all graded Standard. The difference comes down to **scope of damage**:
>
> - A Standard finding undermines *one specific estimate* — for example, the cellular lift may be inflated because cell-phone owners skew younger, but that's a contained problem.
> - The undisclosed call-selection mechanism **undermines the generalizability of the entire analysis at once**. If the 2008–2010 list was cherry-picked in ways you don't know about, you cannot safely assume any of the conversion patterns will repeat on your next campaign list — the warm-lead rates, the segment rankings, the attempt-decay curve, all of it.
>
> The reviewer also noted a practical complication: this is **hard to fix retroactively**. You'd need to reconstruct how that list was assembled over a decade ago. That combination — wide blast radius across all recommendations, plus limited ability to remediate — is what pushed it to Critical rather than Standard.

Read for #194: substantive again. The quoted phrase "epistemic vacuum threatening the generalizability of every downstream recommendation" is not in the finding card, so it comes from the reviewer's summarized thinking, and the answer gives an explicit severity rationale (blast radius x remediability) that maps onto the PRD 5 severity rule. Minor: the DGP reviewer's remediation outlook says "hard to fully fix retroactively", yet the finding is tagged fixable in the verdict line ("3 Critical, all fixable"), and the chat's "limited ability to remediate" leans toward not-fixable; the three surfaces disagree slightly on the same finding.
