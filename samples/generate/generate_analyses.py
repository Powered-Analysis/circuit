"""Generate a real AI analysis of one of the sample datasets with one provider.

Each provider gets the same stakeholder prompt (samples/prompts/<dataset>.md) and a
way to run Python against the dataset, so the analysis is genuinely computed by the
model, not dictated by us:

  * openai  - Responses API + a `run_python` function tool backed by py_worker.py
  * gemini  - google-genai + the same `run_python` function tool
  * claude  - Claude Code CLI (`claude -p`) with Bash/Write access to the same venv
              (no Anthropic API key is available locally; the CLI uses the local login)

Usage (from samples/):
  .venv/bin/python generate/generate_analyses.py --provider openai --dataset bike_sharing [--careful] [--model M]

Env: OPENAI_API_KEY / GEMINI_API_KEY (load backend/.env first). Outputs land in
samples/analyses/<id>/ : analysis.md, figures/*.png, transcript.json(l), meta.json, prompt.md.
Scratch work happens outside the repo (so a nested Claude Code run never sees this
repo's CLAUDE.md) and is copied back on completion.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SAMPLES_DIR = Path(__file__).resolve().parent.parent
PROMPTS_DIR = SAMPLES_DIR / "prompts"
DATASETS_DIR = SAMPLES_DIR / "datasets" / "prepared"
ANALYSES_DIR = SAMPLES_DIR / "analyses"
VENV_PYTHON = SAMPLES_DIR / ".venv" / "bin" / "python"
WORKER = Path(__file__).resolve().parent / "py_worker.py"

DATASET_FILES = {
    "bank_marketing": ["bank_marketing.csv"],
    "bike_sharing": ["bike_sharing_day.csv"],
    "online_retail": ["online_retail_II.csv"],
}

DEFAULT_MODELS = {
    "openai": "gpt-5-mini",
    "gemini": "gemini-3.5-flash",
    "claude": "claude-haiku-4-5",
}

TOOL_DESCRIPTION = (
    "Run Python code in a persistent session (variables persist between calls). "
    "pandas, numpy, scipy, statsmodels, scikit-learn, matplotlib (Agg) and seaborn are "
    "available. Returns stdout and stderr. Save charts as PNG files under ./figures/."
)

MAX_TOOL_ROUNDS = 90
BUDGET_NUDGE = (
    "You have used up your analysis budget and can no longer run Python. Using only the "
    "results you already have, write your complete final report now, in Markdown, as "
    "described in your instructions."
)
EXEC_TIMEOUT_S = 300
STDOUT_LIMIT = 6000
STDERR_LIMIT = 2500


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head, tail = limit * 2 // 3, limit // 3
    return text[:head] + f"\n... [{len(text) - limit} chars truncated] ...\n" + text[-tail:]


# ── Persistent Python worker ─────────────────────────────────────────────────

class PythonSession:
    def __init__(self, workdir: Path):
        self.workdir = workdir
        self.proc: subprocess.Popen | None = None
        self.calls: list[dict] = []
        self._start()

    def _start(self) -> None:
        self.proc = subprocess.Popen(
            [str(VENV_PYTHON), str(WORKER)],
            cwd=self.workdir,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )

    def run(self, code: str) -> str:
        assert self.proc and self.proc.stdin and self.proc.stdout
        started = time.time()
        self.proc.stdin.write(json.dumps({"code": code}) + "\n")
        self.proc.stdin.flush()
        # Poll for a response line with a timeout; kill + restart on overrun.
        import select

        ready, _, _ = select.select([self.proc.stdout], [], [], EXEC_TIMEOUT_S)
        if not ready:
            self.proc.kill()
            self._start()
            result = {
                "ok": False,
                "stdout": "",
                "stderr": f"Execution timed out after {EXEC_TIMEOUT_S}s. The Python session was restarted; "
                "all variables were lost, so reload the data.",
            }
        else:
            line = self.proc.stdout.readline()
            result = json.loads(line) if line else {"ok": False, "stdout": "", "stderr": "worker died"}
            if not line:
                self._start()
        elapsed = round(time.time() - started, 2)
        self.calls.append({"code": code, "elapsed_s": elapsed, **result})
        parts = []
        if result["stdout"]:
            parts.append(_truncate(result["stdout"], STDOUT_LIMIT))
        if result["stderr"]:
            parts.append("[stderr]\n" + _truncate(result["stderr"], STDERR_LIMIT))
        if not parts:
            parts.append("(no output)")
        return "\n".join(parts)

    def close(self) -> None:
        if self.proc:
            self.proc.kill()


# ── Providers ────────────────────────────────────────────────────────────────

def run_openai(model: str, system: str, user: str, session: PythonSession, effort: str) -> tuple[str, list, dict]:
    from openai import OpenAI

    client = OpenAI()
    tools = [{
        "type": "function",
        "name": "run_python",
        "description": TOOL_DESCRIPTION,
        "parameters": {
            "type": "object",
            "properties": {"code": {"type": "string", "description": "Python source to execute."}},
            "required": ["code"],
            "additionalProperties": False,
        },
        "strict": True,
    }]
    transcript: list = []
    usage_total = {"input_tokens": 0, "output_tokens": 0}
    kwargs = dict(model=model, instructions=system, tools=tools, reasoning={"effort": effort})
    resp = client.responses.create(input=[{"role": "user", "content": user}], **kwargs)
    rounds = 0
    while True:
        usage_total["input_tokens"] += resp.usage.input_tokens
        usage_total["output_tokens"] += resp.usage.output_tokens
        transcript.append({"response_id": resp.id, "output": [o.model_dump() for o in resp.output]})
        calls = [o for o in resp.output if o.type == "function_call"]
        if not calls:
            return resp.output_text, transcript, {"usage": usage_total, "rounds": rounds}
        rounds += 1
        outputs = []
        for call in calls:
            code = json.loads(call.arguments)["code"]
            result = session.run(code)
            outputs.append({"type": "function_call_output", "call_id": call.call_id, "output": result})
        if rounds >= MAX_TOOL_ROUNDS:
            outputs.append({"role": "user", "content": BUDGET_NUDGE})
            resp = client.responses.create(previous_response_id=resp.id, input=outputs, model=model, instructions=system, reasoning={"effort": effort})
        else:
            resp = client.responses.create(previous_response_id=resp.id, input=outputs, **kwargs)


def run_gemini(model: str, system: str, user: str, session: PythonSession, effort: str | None) -> tuple[str, list, dict]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    # Gemini 3+ exposes thinking_level (low/medium/high); None keeps the model default,
    # which is what the set-A gemini-3.5-flash runs used.
    thinking = types.ThinkingConfig(thinking_level=effort) if effort else None
    fn = types.FunctionDeclaration(
        name="run_python",
        description=TOOL_DESCRIPTION,
        parameters=types.Schema(
            type="OBJECT",
            properties={"code": types.Schema(type="STRING", description="Python source to execute.")},
            required=["code"],
        ),
    )
    config = types.GenerateContentConfig(
        system_instruction=system,
        tools=[types.Tool(function_declarations=[fn])],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        thinking_config=thinking,
    )
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=user)])]
    transcript: list = []
    usage_total = {"input_tokens": 0, "output_tokens": 0}
    rounds = 0
    while True:
        resp = client.models.generate_content(model=model, contents=contents, config=config)
        um = resp.usage_metadata
        usage_total["input_tokens"] += (um.prompt_token_count or 0) if um else 0
        usage_total["output_tokens"] += (um.candidates_token_count or 0) if um else 0
        cand = resp.candidates[0]
        contents.append(cand.content)
        transcript.append(cand.content.model_dump(mode="json", exclude_none=True))
        fcs = [p.function_call for p in (cand.content.parts or []) if p.function_call]
        if not fcs:
            # Skip thought parts: with thinking enabled Gemini can return its
            # reasoning as text parts flagged `thought=True`, which the Gemini
            # app never shows a user and must not end up in the pasted report.
            text = "".join(
                p.text for p in (cand.content.parts or []) if p.text and not getattr(p, "thought", False)
            )
            return text, transcript, {"usage": usage_total, "rounds": rounds}
        rounds += 1
        parts = []
        for fc in fcs:
            code = (fc.args or {}).get("code", "")
            result = session.run(code)
            parts.append(types.Part.from_function_response(name=fc.name, response={"output": result}))
        contents.append(types.Content(role="user", parts=parts))
        transcript.append({"tool_results": [p.model_dump(mode="json", exclude_none=True) for p in parts]})
        if rounds >= MAX_TOOL_ROUNDS:
            # Budget exhausted: withhold the tool and ask for the report in a
            # separate user turn (mixing the nudge into the function-response
            # turn confused the model).
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text=BUDGET_NUDGE)]))
            config = types.GenerateContentConfig(system_instruction=system, thinking_config=thinking)


def run_claude_cli(model: str, system: str, user: str, workdir: Path, effort: str | None) -> tuple[str, list, dict]:
    venv_bin = str(VENV_PYTHON.parent)
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")
    allowed = ",".join([
        "Bash(python:*)", "Bash(python3:*)", f"Bash({venv_bin}/python:*)",
        "Bash(ls:*)", "Bash(head:*)", "Bash(wc:*)", "Bash(cat:*)", "Bash(mkdir:*)",
        "Read", "Write", "Edit", "Glob", "Grep",
    ])
    cmd = [
        "claude", "-p", user, "--model", model, "--system-prompt", system,
        "--output-format", "stream-json", "--verbose", "--max-turns", "80",
        "--allowedTools", allowed,
    ]
    if effort:
        cmd += ["--effort", effort]
    proc = subprocess.run(cmd, cwd=workdir, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=3600)
    events = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            events.append({"raw": line})
    result_events = [e for e in events if e.get("type") == "result"]
    final = result_events[-1] if result_events else {}
    text = final.get("result", "") or ""
    tool_calls = sum(
        1 for e in events if e.get("type") == "assistant"
        for b in (e.get("message", {}).get("content") or []) if isinstance(b, dict) and b.get("type") == "tool_use"
    )
    meta = {
        "usage": final.get("usage"),
        "total_cost_usd": final.get("total_cost_usd"),
        "num_turns": final.get("num_turns"),
        "tool_calls": tool_calls,
        "session_id": final.get("session_id"),
        "stderr_tail": proc.stderr[-2000:],
        "returncode": proc.returncode,
    }
    return text, events, meta


# ── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", required=True, choices=list(DEFAULT_MODELS))
    ap.add_argument("--dataset", required=True, choices=list(DATASET_FILES))
    ap.add_argument("--model")
    ap.add_argument("--careful", action="store_true", help="append the 'be rigorous' suffix to the prompt")
    ap.add_argument("--effort", help="reasoning effort: OpenAI reasoning.effort (default medium), Gemini thinking_level, Claude CLI --effort (default: provider default)")
    ap.add_argument("--id", help="analysis id (default: <dataset>__<provider>[__careful]; <dataset>__<model>[__careful] when --model is given)")
    args = ap.parse_args()

    model = args.model or DEFAULT_MODELS[args.provider]
    effort = args.effort or ("medium" if args.provider == "openai" else None)
    slug = args.model.replace("/", "-") if args.model else args.provider
    analysis_id = args.id or f"{args.dataset}__{slug}" + ("__careful" if args.careful else "")
    out_dir = ANALYSES_DIR / analysis_id
    if out_dir.exists():
        sys.exit(f"{out_dir} already exists; remove it or pass --id")

    system_file = "system_claude_cli.md" if args.provider == "claude" else "system.md"
    system = (PROMPTS_DIR / system_file).read_text()
    user = (PROMPTS_DIR / f"{args.dataset}.md").read_text()
    if args.careful:
        user += (PROMPTS_DIR / "careful_suffix.md").read_text()

    # Scratch workdir outside the repo (see module docstring).
    workdir = Path(tempfile.mkdtemp(prefix=f"circuit-sample-{analysis_id}-"))
    (workdir / "data").mkdir()
    (workdir / "figures").mkdir()
    for fname in DATASET_FILES[args.dataset]:
        os.symlink(DATASETS_DIR / fname, workdir / "data" / fname)

    started = dt.datetime.now(dt.timezone.utc)
    t0 = time.time()
    session = None
    try:
        if args.provider == "openai":
            session = PythonSession(workdir)
            text, transcript, meta = run_openai(model, system, user, session, effort)
        elif args.provider == "gemini":
            session = PythonSession(workdir)
            text, transcript, meta = run_gemini(model, system, user, session, effort)
        else:
            text, transcript, meta = run_claude_cli(model, system, user, workdir, effort)
    finally:
        if session:
            session.close()
    elapsed = round(time.time() - t0, 1)

    out_dir.mkdir(parents=True)
    (out_dir / "analysis.md").write_text(text)
    (out_dir / "prompt.md").write_text(user)
    figures = sorted(p for p in (workdir / "figures").glob("*.png"))
    if figures:
        (out_dir / "figures").mkdir()
        for fig in figures:
            shutil.copy2(fig, out_dir / "figures" / fig.name)
    # Anything else the model wrote (scripts, csv exports) is kept for provenance.
    extras = [p for p in workdir.iterdir() if p.name not in {"data", "figures"} and p.is_file()]
    if extras:
        (out_dir / "workdir").mkdir()
        for p in extras:
            shutil.copy2(p, out_dir / "workdir" / p.name)
    if args.provider == "claude":
        with (out_dir / "transcript.jsonl").open("w") as fh:
            for e in transcript:
                fh.write(json.dumps(e) + "\n")
    else:
        (out_dir / "transcript.json").write_text(json.dumps(transcript, indent=1, default=str))
        (out_dir / "python_calls.json").write_text(json.dumps(session.calls if session else [], indent=1))
    meta_out = {
        "id": analysis_id,
        "provider": args.provider,
        "model": model,
        "effort": effort,
        "dataset": args.dataset,
        "dataset_files": DATASET_FILES[args.dataset],
        "careful_variant": args.careful,
        "system_prompt_file": system_file,
        "system_prompt_sha": _sha(system),
        "user_prompt_sha": _sha(user),
        "started_at": started.isoformat(),
        "elapsed_s": elapsed,
        "figures": [f.name for f in figures],
        "report_chars": len(text),
        "python_calls": len(session.calls) if session else None,
        **meta,
    }
    (out_dir / "meta.json").write_text(json.dumps(meta_out, indent=1, default=str))
    print(f"[{analysis_id}] done in {elapsed}s -> {out_dir} ({len(text)} chars, {len(figures)} figures)")


if __name__ == "__main__":
    main()
