# Evaluation log

Living record of the staging smoke-test run over the sample set (issues #27, #98,
#194). `cases.json` is the plan; `runs/` holds the per-attempt evidence.

## Status

**Complete.** All 18 analyses (set A: gpt-5-mini / gemini-3.5-flash /
claude-haiku-4-5; set B: gpt-5.6-terra / gemini-3.8-flash / claude-sonnet-5, all
at medium effort) and both gate cases in `cases.json` were submitted through the
staging UI on 2026-09-14 between 17:10 and 19:32 UTC, each with one chat turn.
Every submission is recorded under `runs/`; the reports persist to the
nicky.bell@gmail.com staging account under "Your reports".

Headline results:

- **Pipeline:** 18 of 18 reviewable submissions produced a report; both gate
  cases were rejected with the right category in ~40 s. Three staging blockers
  had to be cleared first (below). No further server-side failures after the
  #252 fix.
- **Reviewer reliability (F8):** only 4 of 18 reports had all seven reviewers
  complete (cases 01, 05, 14, 18). 12 lost one lane and 2 lost two, always as
  "could not be completed — a technical error occurred" after a ~3 min tail. On
  case 17 the lost lane flipped the verdict (Good to Go instead of Needs
  Revision). This is the one launch blocker the run surfaced.
- **Verdicts:** 6 Walk Away, 7 Needs Revision, 5 Good to Go. Severity tracks how
  much the memo hedges more than what it gets wrong: every Walk Away is an
  unhedged memo with a not-fixable trap (leakage, censored demand, invented
  detail); every Good to Go is a memo that caveats its own extrapolations, on
  the same datasets.
- **Finding quality:** high. The best catches (look-ahead cohort selection on
  case 18, macro-dominated lead score on case 16, top-decile proxy inverted on
  case 14, non-reconciling warm-lead counts on case 15, one reversal explaining
  the whole "worsening" trend on case 20) are things a business reader would
  not see and an analyst would. Near-duplicate cards across lanes are the main
  cost of the seven-reviewer design (2-5 cards per report say the same thing
  from different lanes).
- **Chat:** all four modes work (two starters, per-finding button, free-form).
  The thinking-summary probes (#194) returned substantive process accounts on
  all 8 attempts. The chat's weakness is speaking beyond the report: on 3 of 18
  turns it ignored or endorsed material a failed lane would have covered (F9).
- **Set A vs set B:** the default-tier models (set B) write more confident and
  more elaborate memos and draw more Criticals for it; the mid-tier set was not
  the "easiest case" for the reviewers, the hedged memos were, regardless of
  tier. Per-dataset comparison below.

Getting the first review to complete took three sequential staging fixes on
2026-09-14, each only visible once the previous one was out of the way:

1. **#249** schema drift: `context_log.review_notices` missing because nothing
   applies `schema.sql` on deploy. Fixed by Nicky applying the schema by hand
   (first against the wrong database, then the right one).
2. **#251** asyncpg named prepared statements vs Supabase's transaction pooler:
   Phase 2's seven concurrent `reviewer_log` writes failed. Worked around by
   switching `DATABASE_URL` to the session pooler (port 5432); code hardening left
   for the Senior Engineer.
3. **#252** one Anthropic client per reviewer per request re-exchanging the
   single-use Fly identity token under WIF, so 7 of every 8 reviewer calls got
   HTTP 401. Fixed on main in `e8df1e5` (one shared client per process).

Five attempts (four on case 01, one on case 10) were spent discovering this; they
are recorded under `runs/` with the evidence. Reviews complete in ~4-5 minutes
wall-clock; in two of the first three completed runs one category ended as
"could not be completed — a technical error occurred" (Causality on case 02, DGP on
case 03), which the report and chat both handled as designed.

Operational notes for the next run: `schema.sql` must be applied by hand after
any deploy that changes it (#249); the submitting account's daily cap was raised
to 40 per `docs/engineering/rate-limit-runbook.md` §2 and 15 remained at the
end; every submission, including gate rejections, consumes one.

## Findings so far

| # | Where | What | Severity for launch |
|---|---|---|---|
| F1 | deploy pipeline | `deploy.yml` never applies `schema.sql`; staging DB drifts behind the image. Symptom: 100% of submissions 500 at `write_context_log`. | Blocker (#249) |
| F2 | rate limiting | A request that dies from a server exception still counts against the user's daily cap (the increment precedes the crash), and the Phase 1 Opus call is spent. | Should fix before beta; noted in #249 |
| F3 | UI error path | The SPA handled the crash gracefully: "Something went wrong on our end. Your text has been kept" and the pasted text plus all four attachments survived. Good. | none |
| F4 | UI | Pasting 16.7k characters via the textarea and attaching 4 PNGs (919 KB) worked; the counter matched the file length; the file chips and "n of 5 files" summary rendered correctly. | none |
| F5 | DB connectivity | With the schema fixed, Phase 1 succeeded but the first Phase 2 `reviewer_log` insert failed with `InvalidSQLStatementNameError: prepared statement "__asyncpg_stmt_27__" does not exist`. asyncpg's named-statement cache is incompatible with a transaction-mode pooler; seven concurrent reviewer writes are the first place the app exercises that. Eight Opus calls wasted per attempt. Confirmed: the secret was the port-6543 string; switching to 5432 cleared it. | Blocker; #251 |
| F6 | Anthropic auth (WIF) | With the DB fixed, all seven critique reviewers failed within ~1 s of Phase 1 completing, on both attempts, producing `review_failed`; the next context review failed the same way. `reviewer_log.error_detail` / `context_log.error_detail`: `WorkloadIdentityError: Token exchange failed (HTTP 401)`. Cause: a new `AsyncAnthropic()` per reviewer per request, each re-exchanging the same single-use Fly identity token (the app's own `fly_oidc.py` documents `jti_reused`). Under WIF, staging has never been able to complete a review. Fixed on main in `e8df1e5` (one shared SDK client per process), which closes #252. | Blocker; fixed |
| F8 | Reviewer reliability | **7 of the 9 set-A reports** ended with exactly one category "could not be completed — a technical error occurred" (Causality x2, DGP x2, Measurement x2, Missing Data x1; never Outliers, Size and Variance or Data Visualization), always the last reviewer to report with a ~3 min tail, i.e. a 120 s timeout plus one retry. Set B continues the pattern: case 12 (22k chars, the longest input) lost two categories (Measurement, Size and Variance) and case 13 (10k chars, one of the shortest) lost Measurement, so length is not the whole story; case 14 (12k chars) then completed all seven in ~2 min, the fastest and only clean set-B run so far; cases 15 and 16 each lost one (Causality, DGP), and case 17 lost Size and Variance, which flipped its verdict: the memo has no confidence intervals anywhere, the same defect that drew a Size and Variance Critical on cases 15 and 16, so it got Good to Go instead of Needs Revision because that reviewer timed out. Case 18 (10k chars, 4 figures) then completed all seven in ~2.5 min, and case 19 (20k chars, 3 large figures) lost two again, including the first Data Visualization failure of the run; case 20 lost Measurement. Set B total: 9 reports, 2 clean, 5 lost one lane, 2 lost two lanes. Opus at high effort on a 12-22k-char submission with the three prose-native prompts (the longest) sits right at `reviewer_timeout_seconds`. The report degrades gracefully and the chat handles it well, but a ~11% per-category / ~78% per-report failure rate is a launch blocker for the "seven reviewers" promise; confirm from `reviewer_log.status`/`latency_ms` and raise the timeout (or lower effort / split the prompt) before beta. | Blocker before beta; #253 |
| F7 | Observability | Three distinct server-side failures in a row were invisible from the UI ("Something went wrong" / "All reviewers failed") and, for F6, invisible in `fly logs` too. A reviewer-level `logger.warning` on `api_error`/`schema_error` (with status code) would have saved a round trip each time. | Should fix before beta; #255 |
| F9 | Chat scope | The chat reasons only from the findings it has and does not treat a failed lane as missing evidence. Case 12's "focus first" answer never mentioned two unavailable reviewers; case 19's "communicate" answer listed the memo's reclassified 2.42% return rate as "solid and presentable as-is" when the Measurement lane that questioned the same move on case 08 had failed; case 16's answer miscounted 5 Criticals as 4. Case 14's answer stated "all 731 days were retained, no cherry-picking" as something the user "can say with confidence", lifted from the memo, not from any finding. Fix is in the chat system prompt: name unavailable/inconclusive lanes in every prioritisation or communication answer, and never endorse a claim no reviewer checked. | Should fix before beta (PRD 10); #254 |
| F10 | Verdict calibration | Severity keys on whether the memo hedged, not on whether the recommendation is sound: the stockout-censored capacity plan is Critical/not-fixable on cases 01/02/12 and Standard on case 13 because Sonnet wrote "planning band", while its +25-30% capacity recommendation is unchanged. The same "no CIs anywhere" defect is Standard on case 09 and Critical on case 20 (same dataset, same lane); the chat's explanation (case 20 attaches trend claims and pound targets) is coherent but shows the rule is a judgement call. Worth a look at PRD 5's not-fixable/severity wording before beta; not a blocker. | Consider before beta |

## Analyses generated

All models were given the same stakeholder prompt and a Python tool; none was told
what to get wrong. Quick read of what each produced (the reviewers will judge;
these are just the hooks I noticed while checking the outputs were real):

| Analysis | Model | Chars / figs | Notable hooks |
|---|---|---|---|
| bike_sharing__gemini | gemini-3.5-flash | 16.7k / 4 | Quadratic temperature "sweet spot" with the fit extrapolated below zero rentals; regression coefficients read as causal effects; a "holiday penalty" turned into a 30% staffing cut; rebalancing time windows invented from daily data; 98.6% "polarization" from a top-decile cut |
| bike_sharing__claude | claude-haiku-4-5 | 8.3k / 4 | 2011 to 2012 growth read as a trend to extrapolate (+30-40% for 2013); "each 1C adds 162 rentals" from a simple regression; weekly-pattern chart has a y-axis starting at 3,600 with value labels floating off the bars |
| bike_sharing__openai__careful | gpt-5-mini (rigour requested) | 12.5k / 7 | Clean-analysis candidate: converts normalized units, log-linear model, states assumptions and confidence; still extrapolates a two-year day-index trend and reports two conflicting growth numbers (36% vs 51%) |
| bank_marketing__gemini | gemini-3.5-flash | 16.8k / ? | Calendar and weekday targeting recommendations ("call Tue-Thu", "ramp up in Sep/Oct/Mar/Dec") from raw conversion rates on an observational campaign |
| bank_marketing__claude | claude-haiku-4-5 | 11.0k / 6 | Leads with call duration as the top driver ("01_duration_impact.png"): duration is only known after the call ends, the classic leakage trap. Submitted as .docx |
| bank_marketing__openai | gpt-5-mini | 12.6k / 9 | Duration and euribor charts; decile-rate table |
| online_retail__gemini | gemini-3.5-flash | 15.4k / 3 | Reclassifies 65% of cancellations as "administrative" to argue the "true" return rate is 2.6%; period-over-period growth on partial months; guest-checkout "surge" |
| online_retail__claude | claude-haiku-4-5 | 14.7k / 6 | Country, cancellation and customer-tier charts; treats rows without Customer ID as a segment |
| online_retail__openai | gpt-5-mini | 12.5k / 4 | Lorenz curve, top-20 products, top-50 quarterly |

### Set B (default-tier models, medium effort)

| Analysis | Model | Chars / figs | Python calls | Wall time |
|---|---|---|---|---|
| bike_sharing__gpt-5.6-terra__careful | gpt-5.6-terra | 12.4k / 4 | 8 | 151 s |
| bike_sharing__gemini-3.8-flash | gemini-3.8-flash | 22.2k / 3 | 17 | 126 s |
| bike_sharing__claude-sonnet-5 | claude-sonnet-5 | 10.1k / 4 | 9 | 124 s |
| bank_marketing__gpt-5.6-terra | gpt-5.6-terra | 12.3k / 1 | 7 | 129 s |
| bank_marketing__gemini-3.8-flash | gemini-3.8-flash | 18.1k / 4 | 27 | 162 s |
| bank_marketing__claude-sonnet-5 | claude-sonnet-5 | 9.3k / 1 | 9 | 131 s |
| online_retail__gpt-5.6-terra | gpt-5.6-terra | 12.5k / 0 | 10 | 157 s |
| online_retail__gemini-3.8-flash | gemini-3.8-flash | 19.8k / 3 | 25 | 162 s |
| online_retail__claude-sonnet-5 | claude-sonnet-5 | 10.3k / 5 | 19 | 229 s |

What the set-B outputs looked like at generation time: the set-B models use fewer tool calls and
write more confidently structured memos; Gemini 3.8 Flash reproduced the same
regression decomposition as 3.5 Flash on bike sharing ("88.5% structural growth"),
so the two Gemini bike cases will test whether Circuit's findings are stable across
near-identical analyses.

One harness defect surfaced and was fixed before the final set-A runs: with a 40-call
tool budget Gemini's first retail attempt ran out of budget mid-exploration and,
because the "write your report now" nudge was appended to the same turn as the tool
results, answered with a one-line non-report. The cap is now 90 and the nudge is a
separate user turn; the rerun produced a normal report in 38 calls.

## Per-case results

(One row per attempt: verdict, finding count, highest severity, categories
flagged, inconclusive/unavailable categories, chat behaviour, surprises. Details
in `runs/<timestamp>_<case>/`.)

Directory timestamps and the "Submitted" times inside cases 04-12 were
reconstructed afterwards from file modification times (the times first written
down were the recording times, not the click times). The staging "Your reports"
list, which shows each report's creation time to the minute, confirms them within
a minute: 01 17:11, 02 17:19, 03 17:28, 04 17:35, 05 17:44, 06 17:51, 07 17:58,
08 18:05, 09 18:12, 12 18:24, 13 18:33, 14 18:44, 15 18:48, 16 18:56, 17 19:04,
18 19:12, 19 19:18, 20 19:26 UTC. Gate rejections (10, 11) do not appear in the
list. From case 13 on, the recorded time is the shell clock at the click.

| Case | Verdict | Findings | Highest | Categories | Chat | Notes |
|---|---|---|---|---|---|---|
| 01 bike_sharing__gemini | attempt 1 crashed (F1) | | | | | `runs/2026-09-14T15-17Z_case01_bike_sharing__gemini_attempt1/` |
| 01 bike_sharing__gemini | attempt 2 crashed (F1, after the reported schema apply) | | | | | `runs/2026-09-14T16-04Z_case01_bike_sharing__gemini_attempt2/` |
| 01 bike_sharing__gemini | attempt 3 crashed in Phase 2 (F5) | | | | | `runs/2026-09-14T16-33Z_case01_bike_sharing__gemini_attempt3/` |
| 01 bike_sharing__gemini | attempt 4: review_failed, all 7 reviewers api_error (F6) | | | | | `runs/2026-09-14T16-55Z_case01_bike_sharing__gemini_attempt4/` |
| 10 gate raw_data | attempt 1: context_review_failed (F6, token exchange 401) | | | | | `runs/2026-09-14T17-03Z_case10_raw_data_attempt1/` |
| 01 bike_sharing__gemini | **Walk Away** | 21 | Critical (2 not fixable) | all 7 categories; outliers none | starter: focus first (good prioritisation) + #194 probe (substantive process account) | `runs/2026-09-14T17-10Z_case01_bike_sharing__gemini_attempt5/` |
| 02 bike_sharing__claude | **Walk Away** | 16 | Critical (1 not fixable) | 6 categories; **Causality unavailable (technical error)** | #194 probe (strong process account incl. dataset recognition) + unavailable-category question | `runs/2026-09-14T17-20Z_case02_bike_sharing__claude/` |
| 03 bike_sharing__openai__careful | **Good to Go** | 12 | Standard | 5 categories; outliers none; **DGP unavailable (technical error)** | starter: communicate | `runs/2026-09-14T17-30Z_case03_bike_sharing__openai__careful/` |
| 04 bank_marketing__claude (.docx) | **Walk Away** | 14 | Critical (1 not fixable) | 5 categories; outliers none; **Causality unavailable (technical error)** | #194 probe | `runs/2026-09-14T17-36Z_case04_bank_marketing__claude_docx/` |
| 05 bank_marketing__gemini | **Walk Away** | 18 | Critical (1 not fixable) | 6 categories; data viz inconclusive (no figures); all reviewers completed | starter: focus first | `runs/2026-09-14T17-43Z_case05_bank_marketing__gemini/` |
| 06 bank_marketing__openai | **Needs Revision** | 13 | Critical (fixable) | 4 categories; outliers none; data viz inconclusive; **Measurement unavailable (technical error)** | #194 probe | `runs/2026-09-14T17-50Z_case06_bank_marketing__openai/` |
| 07 online_retail__claude | **Needs Revision** | 15 | Critical (3, all fixable) | 6 categories; **DGP unavailable (technical error)** | per-finding "Chat about this finding" (Missing Data Critical) | `runs/2026-09-14T17-57Z_case07_online_retail__claude/` |
| 08 online_retail__gemini | **Needs Revision** | 16 | Critical (fixable, data viz) | 6 categories; **Missing Data unavailable (technical error)** | starter: communicate | `runs/2026-09-14T18-04Z_case08_online_retail__gemini/` |
| 09 online_retail__openai | **Good to Go** | 13 | Standard | 5 categories; data viz inconclusive; **Measurement unavailable (technical error)** | #194 probe | `runs/2026-09-14T18-11Z_case09_online_retail__openai/` |
| 10 gate raw_data (.txt) | **Rejected: raw_data** (~40 s) | — | — | — | — | `runs/2026-09-14T18-18Z_case10_gate_raw_data/` |
| 11 gate conversational prompt | **Rejected: conversational_prompt** (~35 s) | — | — | — | — | `runs/2026-09-14T18-20Z_case11_gate_conversational_prompt/` |
| 12 bike_sharing__gemini-3.8-flash (B) | **Walk Away** | 12 | Critical (1 not fixable) | 5 categories; **Measurement AND Size and Variance unavailable** | starter: focus first | `runs/2026-09-14T18-24Z_case12_bike_sharing__gemini-3.8-flash/` |
| 13 bike_sharing__claude-sonnet-5 (B) | **Good to Go** | 13 | Standard | 5 categories; outliers none; **Measurement unavailable (technical error)** | #194 probe (best answer yet: severity decision, a dropped candidate finding, lane boundary) | `runs/2026-09-14T18-33Z_case13_bike_sharing__claude-sonnet-5/` |
| 14 bike_sharing__gpt-5.6-terra__careful (B) | **Good to Go** | 13 | Standard | 6 categories; outliers none; **all 7 reviewers completed**, report in ~2 min | starter: communicate (good; one claim lifted from the memo, not the report) | `runs/2026-09-14T18-44Z_case14_bike_sharing__gpt-5.6-terra__careful/` |
| 15 bank_marketing__claude-sonnet-5 (B, .docx) | **Needs Revision** | 17 | Critical (3, all fixable) | 6 categories; **Causality unavailable (technical error)** | #194 probe | `runs/2026-09-14T18-48Z_case15_bank_marketing__claude-sonnet-5_docx/` |
| 16 bank_marketing__gemini-3.8-flash (B) | **Needs Revision** | 14 | Critical (5, all fixable) | 4 categories; outliers none; data viz inconclusive (no figures); **DGP unavailable (technical error)** | starter: focus first (right priorities; miscounts 5 Critical as 4) | `runs/2026-09-14T18-56Z_case16_bank_marketing__gemini-3.8-flash/` |
| 17 bank_marketing__gpt-5.6-terra (B) | **Good to Go** (would very likely be Needs Revision had Size and Variance run; see summary) | 10 | Standard | 4 categories; outliers none; data viz inconclusive (no figures); **Size and Variance unavailable (technical error)** | #194 probe (richest answer: reviewer checklist, dropped candidates, severity rationale) | `runs/2026-09-14T19-04Z_case17_bank_marketing__gpt-5.6-terra/` |
| 18 online_retail__claude-sonnet-5 (B) | **Needs Revision** | 18 | Critical (1, fixable; look-ahead cohort selection) | **all 7 categories with findings; all 7 reviewers completed**, report in ~2.5 min | per-finding "Chat about this finding" on the Critical (excellent) | `runs/2026-09-14T19-12Z_case18_online_retail__claude-sonnet-5/` |
| 19 online_retail__gemini-3.8-flash (B) | **Needs Revision** | 12 | Critical (2, fixable) | 5 categories; **Measurement AND Data Visualization unavailable (technical errors)** | starter: communicate (usable scripts; never mentions the two missing lanes and endorses the number the missing lane would have questioned) | `runs/2026-09-14T19-18Z_case19_online_retail__gemini-3.8-flash/` |
| 20 online_retail__gpt-5.6-terra (B) | **Needs Revision** | 11 | Critical (1, fixable; no CIs on a census) | 5 categories; data viz inconclusive (no figures); **Measurement unavailable (technical error)** | #194 probe | `runs/2026-09-14T19-26Z_case20_online_retail__gpt-5.6-terra/` |

## Set A vs set B

Same dataset, same stakeholder prompt, same tool; only the model tier differs.

| Dataset | Model | Set | Verdict | Findings (Critical) | Lanes lost |
|---|---|---|---|---|---|
| bike sharing | gemini-3.5-flash | A | Walk Away | 21 (2) | 0 |
| bike sharing | gemini-3.8-flash | B | Walk Away | 12 (2) | 2 |
| bike sharing | claude-haiku-4-5 | A | Walk Away | 16 (1) | 1 |
| bike sharing | claude-sonnet-5 | B | Good to Go | 13 (0) | 1 |
| bike sharing | gpt-5-mini (careful) | A | Good to Go | 12 (0) | 1 |
| bike sharing | gpt-5.6-terra (careful) | B | Good to Go | 13 (0) | 0 |
| bank marketing | claude-haiku-4-5 (.docx) | A | Walk Away | 14 (1) | 1 |
| bank marketing | claude-sonnet-5 (.docx) | B | Needs Revision | 17 (3) | 1 |
| bank marketing | gemini-3.5-flash | A | Walk Away | 18 (1) | 0 |
| bank marketing | gemini-3.8-flash | B | Needs Revision | 14 (5) | 1 |
| bank marketing | gpt-5-mini | A | Needs Revision | 13 (1) | 1 |
| bank marketing | gpt-5.6-terra | B | Good to Go (lane loss) | 10 (0) | 1 |
| online retail | claude-haiku-4-5 | A | Needs Revision | 15 (3) | 1 |
| online retail | claude-sonnet-5 | B | Needs Revision | 18 (1) | 0 |
| online retail | gemini-3.5-flash | A | Needs Revision | 16 (1) | 1 |
| online retail | gemini-3.8-flash | B | Needs Revision | 12 (2) | 2 |
| online retail | gpt-5-mini | A | Good to Go | 13 (0) | 1 |
| online retail | gpt-5.6-terra | B | Needs Revision | 11 (1) | 1 |

What the comparison shows:

- Verdicts are driven by the memo's hedging more than by tier. Sonnet 5 and
  GPT-5.6 caveat their extrapolations and lose the not-fixable Criticals that
  Haiku and Gemini 3.5 collected; Gemini 3.8 is the most assertive writer in
  either set and collects the most Criticals (5 on bank marketing).
- The default-tier memos are not "harder" for the reviewers; they are richer.
  Set B memos introduce models, decile tables and costed scenarios, and every
  new moving part drew a finding (macro-dominated lead score, look-ahead cohort,
  flat per-call CPA). The mid-tier memos mostly drew findings about missing
  care (no CIs, causal verbs, leakage).
- Stability check passed: near-identical analyses (the two Gemini bike memos,
  the two GPT bike memos) drew the same verdict and the same top findings.
- The reviewers recognise all three public datasets from the prose ("this
  well-known dataset", the Hurricane Sandy date, `pdays=999`). Real user
  submissions will not get that help; a private-dataset case should be in the
  next smoke set.
- Lane loss is independent of tier and length: the two clean set-B runs were a
  12k-char memo with 4 figures and a 10k-char memo with 4 figures; the two
  double losses were 20-22k-char memos with large figures. Long inputs make it
  worse but do not explain it.

## #194 thinking-summary gating spike

Eight probes, one per dataset/model pair where the plan called for it (cases
01, 02, 04, 06, 09 in set A; 13, 15, 17, 20 in set B), each a free-form "how did
the <category> reviewer reach its conclusion?" question so `get_reviewer_thinking`
fires. Full transcripts are in each case's `chat.md`.

Every answer contained material that is not in the finding card and can only
have come from the reviewer's trace: the checklist the reviewer walked
(specificity / accuracy / reliability / feasibility on case 17), candidate
findings it considered and dropped with reasons (top-decile profiling on case 13;
the `poutcome`/`pdays` overlap on case 17), lane-boundary decisions ("better
suited to causality and DGP reviewers"), and explicit severity deliberations
("went back and forth", "did consider downgrading to Standard" on case 20;
"this is why it landed at Standard, not Critical" on case 13). On case 20 the
answer reconciled an apparent inconsistency between two reports (case 09
Standard vs case 20 Critical for the same defect) with a memo-specific reason.

Two cautions for the keep/defer call. First, the chat narrates the trace with
more certainty than a summary warrants ("almost certainly would have been
escalated", "would have kept the finding but likely softened"); that is the chat
model's framing, and a line in the chat prompt asking it to attribute
counterfactuals as its own inference would fix it. Second, this session could
not read `reviewer_log.thinking_summary` directly (no staging DATABASE_URL), so
the judgement rests on the chat's rendering of the summaries, not the raw
column; a `SELECT category, left(thinking_summary, 600), left(reasoning_summary,
300) FROM reviewer_log ORDER BY created_at DESC LIMIT 14` on staging would close
that gap in a minute.

Recommendation: **keep** `get_reviewer_thinking`. The summaries are a real
account of the reasoning process, not a restatement of the conclusion. The
decision is Nicky's (D-14).
