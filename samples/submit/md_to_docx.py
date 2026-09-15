"""Render an analysis.md into a .docx so one sample exercises Circuit's document
extraction path (context reviewer -> python-docx) instead of pasted text.

Usage: .venv/bin/python submit/md_to_docx.py analyses/<id>/analysis.md out.docx

Deliberately simple: headings, paragraphs, bullet/numbered lists, fenced code as
monospace, tables kept as their raw pipe rows (that is what a user pasting an AI
report into Word would get).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.shared import Pt

_INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")


def _add_runs(paragraph, text: str) -> None:
    for chunk in _INLINE.split(text):
        if not chunk:
            continue
        if chunk.startswith("**") and chunk.endswith("**"):
            paragraph.add_run(chunk[2:-2]).bold = True
        elif chunk.startswith("`") and chunk.endswith("`"):
            run = paragraph.add_run(chunk[1:-1])
            run.font.name = "Courier New"
        else:
            paragraph.add_run(chunk)


def convert(md_path: Path, out_path: Path) -> None:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    in_code = False
    for raw in md_path.read_text().splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            run = doc.add_paragraph().add_run(raw)
            run.font.name = "Courier New"
            run.font.size = Pt(9)
            continue
        if not line.strip():
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            doc.add_heading(m.group(2).strip("# "), level=min(len(m.group(1)), 4))
            continue
        m = re.match(r"^\s*[-*+]\s+(.*)$", line)
        if m:
            _add_runs(doc.add_paragraph(style="List Bullet"), m.group(1))
            continue
        m = re.match(r"^\s*\d+[.)]\s+(.*)$", line)
        if m:
            _add_runs(doc.add_paragraph(style="List Number"), m.group(1))
            continue
        if re.match(r"^\s*\|?\s*:?-{3,}", line):
            continue  # markdown table separator row
        _add_runs(doc.add_paragraph(), line.strip())
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)


if __name__ == "__main__":
    convert(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"wrote {sys.argv[2]}")
