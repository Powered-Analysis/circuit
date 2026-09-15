"""Persistent Python execution worker for the analysis-generation harness.

Reads one JSON object per line from stdin ({"code": "..."}), executes it in a
shared namespace (like a notebook kernel), and writes one JSON line back:
{"ok": bool, "stdout": str, "stderr": str}. If the last statement of a cell is a
bare expression, its repr is appended to stdout, mirroring notebook display so
models that write `df.head()` see something.
"""
from __future__ import annotations

import ast
import contextlib
import io
import json
import sys
import traceback

import matplotlib

matplotlib.use("Agg")

import pandas as pd  # noqa: E402

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 50)

NAMESPACE: dict = {"__name__": "__main__"}


def _run(code: str) -> tuple[bool, str, str]:
    out, err = io.StringIO(), io.StringIO()
    ok = True
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            tree = ast.parse(code, mode="exec")
            last_expr = None
            if tree.body and isinstance(tree.body[-1], ast.Expr):
                last_expr = ast.Expression(tree.body.pop().value)
            exec(compile(tree, "<cell>", "exec"), NAMESPACE)
            if last_expr is not None:
                value = eval(compile(last_expr, "<cell>", "eval"), NAMESPACE)
                if value is not None:
                    print(repr(value) if not hasattr(value, "to_string") else value.to_string())
        except SystemExit:
            pass
        except BaseException:  # noqa: BLE001 - report everything back to the model
            ok = False
            traceback.print_exc(file=err)
    return ok, out.getvalue(), err.getvalue()


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        ok, stdout, stderr = _run(req.get("code", ""))
        sys.stdout.write(json.dumps({"ok": ok, "stdout": stdout, "stderr": stderr}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
