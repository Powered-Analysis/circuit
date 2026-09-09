"""
Enum sync between app/models/output.py and app/db/schema.sql — cross-cutting
invariant named explicitly in docs/team/sdet.md step 3.4 ("enum values
staying in sync between output.py and schema.sql") and in this repo's own
CLAUDE.md ("Enum values here must stay in sync with the enum types in
schema.sql"). Backlog item 6 of issue #43.

This is a structural regression guard, not a spec falsification: it parses
the live `CREATE TYPE ... AS ENUM (...)` bodies out of schema.sql and
compares them against each corresponding Pydantic `str, Enum` in output.py,
so a future edit to either side that drifts from the other fails CI instead
of surfacing as a runtime `InvalidTextRepresentationError` the first time a
Python-side value the DB doesn't know about gets written.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.models.output import (
    ContextRejectionType,
    ContextStatus,
    ReviewerCategory,
    ReviewerStatus,
    Severity,
    Verdict,
)

SCHEMA_SQL_PATH = Path(__file__).resolve().parent.parent / "app" / "db" / "schema.sql"


def _sql_enum_values(type_name: str) -> list[str]:
    text = SCHEMA_SQL_PATH.read_text()
    match = re.search(
        rf"CREATE TYPE {re.escape(type_name)} AS ENUM \((.*?)\)\s*;",
        text,
        re.DOTALL,
    )
    assert match, f"no `CREATE TYPE {type_name} AS ENUM (...)` found in {SCHEMA_SQL_PATH}"
    return re.findall(r"'([^']*)'", match.group(1))


@pytest.mark.parametrize(
    "python_enum,sql_type_name",
    [
        (ReviewerCategory, "reviewer_category"),
        (Severity, "severity_enum"),
        (ReviewerStatus, "reviewer_status"),
        (ContextRejectionType, "context_rejection_type"),
        (ContextStatus, "context_status"),
        (Verdict, "verdict_enum"),
    ],
    ids=lambda v: v if isinstance(v, str) else v.__name__,
)
def test_python_enum_values_match_schema_sql_enum_values(python_enum, sql_type_name):
    python_values = {member.value for member in python_enum}
    sql_values = set(_sql_enum_values(sql_type_name))
    assert python_values == sql_values, (
        f"{python_enum.__name__} in app/models/output.py {sorted(python_values)} "
        f"is out of sync with `{sql_type_name}` in schema.sql {sorted(sql_values)}"
    )
