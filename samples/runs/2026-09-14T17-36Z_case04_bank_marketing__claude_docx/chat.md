# Case 04 chat

## Turn 1 — #194 probe: "How did the DGP reviewer reach its conclusion about selection on the outcome in call duration and frequency?"

Response (~20 s, full):

> Here is how the DGP reviewer actually worked through that specific finding, step by step.
>
> **The Core Insight: Subscribers Exit the Pool** — The reviewer started by asking a simple structural question: *who is still being called on the 4th or 5th attempt?* The answer is revealing — by definition, it can only be people who haven't converted yet. As soon as someone subscribes, the bank stops calling them. So the data is fundamentally truncated: successful customers disappear from later call attempts, which makes later attempts look like they convert poorly, even if the policy itself is neutral.
>
> **The "4+ Calls = 0%" Statistic is an Artifact** — The reviewer flagged the "4+ calls, no subscription: 0.0% (7,080)" figure as the clearest example of this. That zero doesn't mean calling people four times is pointless — it means the pool of people being called four-plus times is, almost by construction, composed almost entirely of people who have already declined repeatedly. The successful people already left the data. The decay curve (13.0% → 11.5% → 10.7% → 7.5%) looks like "more calls hurt," but it's really just showing that the remaining pool gets increasingly self-selected toward non-converters as each round removes the subscribers.
>
> **Call Duration is Co-Determined with the Outcome** — The reviewer applied the same logic to duration. A call runs long *because* the customer is already engaged and interested — the length and the outcome are determined together, in real time, during the same conversation. There is no point before the call where an agent sets "duration = 15 minutes" independently of what the customer does. So the 59.3% conversion rate for long calls doesn't mean long calls *cause* conversion; it means interested customers produce both a long call and a subscription simultaneously. Duration is a symptom, not a lever.
>
> **Why This is "Structurally Unfixable"** — The reviewer concluded this can't be patched with better statistics on the existing data. No reweighting or adjustment restores the missing comparison group, because subscribers are *gone from the record by definition*, and call length is jointly realized with the outcome in a way the data cannot disentangle. That's why this finding is rated **critical and not fixable** — the architecture of how the data was generated makes these estimates unreliable regardless of how the analysis is run.
>
> The honest path forward, in the reviewer's view, is to drop the "extend duration" recommendation entirely and treat the frequency-decay curve as a descriptive observation only — then randomize call-cap policy across comparable prospects to learn the true causal effect.

### #194 read

Again a process narrative ("started by asking a simple structural question", "applied the same logic to duration", "concluded this can't be patched"), with the reviewer's own worked example of the 4+ calls figure. Consistent with the previous two probes: the tool is returning a real account of the reasoning process. One caution for the keep/defer call: the "4+ calls = 0%" artefact reading is slightly off (the memo's 0.0% is the subscription rate among people who received 4+ calls *and* never subscribed, a tautology, not a truncation effect), so the summaries inherit whatever the reviewer got wrong.
