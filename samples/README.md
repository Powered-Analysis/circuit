# Circuit sample analyses

Real AI-generated analyses of three public business datasets, produced so the
full Circuit pipeline (Gate 1 -> context reviewer -> seven critique reviewers ->
report -> chat) can be smoke-tested end to end on staging (issues #27, #98, #194).
Nothing here is hand-written to contain errors: each analysis is what a mid-tier
model actually produced when handed the dataset, a Python tool, and a stakeholder's
question. The traps live in the data (see `datasets/README.md`).

## Layout

| Path | What |
|---|---|
| `datasets/` | Sources, licenses (all CC BY 4.0), checksums, `fetch_datasets.sh`, and `prepared/` inputs the models saw |
| `prompts/` | The shared system prompt (`system.md`; `system_claude_cli.md` for the Claude Code path), one stakeholder prompt per dataset, and the "be rigorous" suffix used for the clean-analysis candidate |
| `generate/` | `generate_analyses.py` (provider adapters + tool loop) and `py_worker.py` (persistent Python session the OpenAI/Gemini models call) |
| `analyses/<dataset>__<provider>[__careful]/` | One directory per analysis: `analysis.md` (what gets submitted), `figures/*.png`, `prompt.md`, `meta.json` (model, tokens, timing), full tool transcript (`transcript.json` + `python_calls.json`, or `transcript.jsonl` for Claude Code) |
| `gate_cases/` | Two Gate-2-rejectable inputs: a raw CSV excerpt and a bare prompt |
| `submit/` | `md_to_docx.py` (renders one analysis to .docx to exercise document extraction) |
| `cases.json` | The submission plan: which analysis, in which modality, with which chat follow-up |
| `runs/` | One directory per staging submission attempt: what was sent, request id / permalink, verdict, findings, chat transcript, notes |
| `evaluation.md` | Verdicts, finding categories and surprises across the run (the material for the #98 comment and the #194 keep/defer call) |

## Models

Two mirrored sets, same prompts, same datasets, same careful variant
(`bike_sharing` x OpenAI), so the sets can be compared reviewer-for-reviewer.

| Set | Provider | Model | Effort | Analysis ids |
|---|---|---|---|---|
| A (mid-tier / fast) | OpenAI | `gpt-5-mini` | reasoning medium | `<dataset>__openai` |
| A | Google | `gemini-3.5-flash` | model default | `<dataset>__gemini` |
| A | Anthropic | `claude-haiku-4-5` | CLI default | `<dataset>__claude` |
| B (what a paying user gets by default) | OpenAI | `gpt-5.6-terra` | reasoning medium | `<dataset>__gpt-5.6-terra` |
| B | Google | `gemini-3.8-flash` | thinking_level medium | `<dataset>__gemini-3.8-flash` |
| B | Anthropic | `claude-sonnet-5` | `--effort medium` | `<dataset>__claude-sonnet-5` |

Set A is the easier target: those models make the obvious mistakes. Set B is the
realistic one, and its errors are subtler, closer to the near-miss cases the
reviewers most need to get right.

OpenAI and Google models call a `run_python` function tool backed by
`py_worker.py` (a persistent session). Anthropic models run through the Claude
Code CLI (`claude -p`) with Bash/Write against the same venv, because no Anthropic
API key exists locally (production authenticates via Workload Identity Federation).

The CLI runs happen in a scratch directory outside this repo so the nested Claude
Code session never sees this repository's `CLAUDE.md`.

## Reproducing

```bash
cd samples
uv venv .venv && uv pip install --python .venv/bin/python pandas numpy matplotlib scipy statsmodels scikit-learn openpyxl seaborn python-docx openai google-genai
./datasets/fetch_datasets.sh
set -a; source ../backend/.env; set +a          # OPENAI_API_KEY, GEMINI_API_KEY
.venv/bin/python generate/generate_analyses.py --provider gemini --dataset bike_sharing                       # set A
.venv/bin/python generate/generate_analyses.py --provider openai --dataset bike_sharing --careful
.venv/bin/python generate/generate_analyses.py --provider claude --dataset online_retail
.venv/bin/python generate/generate_analyses.py --provider openai --model gpt-5.6-terra   --effort medium --dataset bank_marketing   # set B
.venv/bin/python generate/generate_analyses.py --provider gemini --model gemini-3.8-flash --effort medium --dataset online_retail
.venv/bin/python generate/generate_analyses.py --provider claude --model claude-sonnet-5  --effort medium --dataset bike_sharing
```

Runs are not deterministic (sampling, and the models choose their own analysis
path), so a re-run produces a new analysis rather than a copy; the committed
`analyses/` are the ones that were submitted. Each `meta.json` records the model,
prompt hashes, tool-call count, tokens and wall time. A run costs roughly $0.20-0.50
and 2-5 minutes.

## Submitting to Circuit

Submissions go through the real staging UI (https://circuit-staging.fly.dev) as
the signed-in user, one case at a time, following `cases.json`: paste
`analysis.md` (or attach the .docx), attach the referenced figures, submit, wait
for the report, ask the follow-up question, and save the page state under
`runs/`. Reports persist to the submitting account, so they are retrievable
afterwards from "Your reports" or the `/r/<request_id>` permalink recorded in
each run's `meta.json`.

`cases.json` is the plan; `runs/` is what actually happened.
