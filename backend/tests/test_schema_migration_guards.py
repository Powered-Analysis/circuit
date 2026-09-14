"""
`app/db/schema.sql`'s guarded `ALTER TYPE ... RENAME VALUE` migration blocks --
falsifying tests written from spec, independent of the implementation.

Governing spec: `app/db/schema.sql`'s own header (line 3): "Safe to re-run:
tables use IF NOT EXISTS; types use DO blocks." This is CLAUDE.md's stated
contract too ("additive migrations go at the bottom as `ALTER TABLE ... ADD
COLUMN IF NOT EXISTS`") -- the same idempotency guarantee, applied here to the
enum-value renames instead of column adds. The renames themselves are each
tied to a Nicky-ratified decision: reviewer_category's three renames (issue
#87 / PR #177), critique_status's `abandoned` -> `failed` (issue #138), and
verdict_enum's `usable` -> `good_to_go` (Nicky's PR #155 review, later
mirrored into the Python enum by PR #164 / issue #158).

This is a standing coverage gap flagged by five prior SDET runs (see issue
#43's comments on PRs #177, #187, #189, #191): mutating the real
reviewer_category/critique_status/verdict_enum types on the shared
`circuit-ci` Postgres database -- which every other DB-backed test in this
suite reads and writes concurrently via `conftest.py`'s `pool_or_skip` --
would be destructive, and a fresh `psql -f schema.sql` against an empty test
database never actually exercises the rename branch (the un-guarded `CREATE
TYPE` earlier in the same file already creates the enum with its final,
post-rename labels, so the guard's `IF EXISTS(old)` is always false there).
Exercising the guard for real needs a database that still carries the
pre-rename labels, which needs a disposable Postgres database of its own.

`ubuntu-latest` GitHub Actions runners (and this sandbox) ship a local
PostgreSQL cluster, stopped by default, plus passwordless sudo for the
runner's own OS user -- enough to start it and drive `createdb`/`psql` as
the `postgres` superuser without touching `DATABASE_URL` at all. Skips (not
fails) wherever that isn't true, mirroring `conftest.py`'s `pool_or_skip`
convention for the DB-free `backend-tests.yml` PR gate.
"""
from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

import pytest

# These guards need a *local* superuser Postgres (throwaway createdb/dropdb via
# passwordless sudo), which the managed circuit-ci project can't provide -- so unlike
# the pool_or_skip suites they skip when no such local DB exists, even in the
# circuit-ci-backed gate. Reworking them to run against a shared DB is a follow-up.
pytestmark = pytest.mark.db

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_SCHEMA_SQL_RELATIVE = "app/db/schema.sql"

_PRE_RENAME_REVIEWER_CATEGORY = (
    "CREATE TYPE reviewer_category AS ENUM ("
    "'measurement','selection_bias','correlation_causation',"
    "'small_sample_high_variance','missing_data','outliers','data_visualization')"
)
_PRE_RENAME_CRITIQUE_STATUS = (
    "CREATE TYPE critique_status AS ENUM "
    "('in_progress','complete','partial_failure','abandoned','rate_limited')"
)
_PRE_RENAME_VERDICT_ENUM = "CREATE TYPE verdict_enum AS ENUM ('usable','needs_revision','walk_away')"


def _sudo_pg(*args: str) -> subprocess.CompletedProcess:
    # cwd=_BACKEND_DIR, not an absolute path, because `postgres` has no search
    # permission on the runner's home directory tree above `backend/` -- a
    # relative path resolves against the already-open cwd fd instead of
    # re-walking from `/`, which is why this needs no extra grants.
    return subprocess.run(
        ["sudo", "-n", "-u", "postgres", *args],
        cwd=_BACKEND_DIR, capture_output=True, text=True, check=True,
    )


def _local_postgres_or_skip() -> None:
    # Best-effort start -- a no-op (and never raises) if already running or if
    # `service` isn't how this box manages Postgres; the psql probe below is
    # what actually decides skip-vs-proceed.
    subprocess.run(["sudo", "-n", "service", "postgresql", "start"], capture_output=True)
    try:
        _sudo_pg("psql", "-c", "SELECT 1")
    except Exception as exc:  # noqa: BLE001 -- any failure here means "skip", not "error"
        pytest.skip(f"no local Postgres reachable via passwordless sudo ({type(exc).__name__}: {exc})")


@pytest.fixture
def throwaway_db():
    """A brand-new, empty local database, dropped after the test. Never the
    shared `circuit-ci` database other suites' `pool_or_skip` tests use."""
    _local_postgres_or_skip()
    name = f"circuit_migration_test_{uuid.uuid4().hex[:8]}"
    _sudo_pg("createdb", name)
    try:
        yield name
    finally:
        subprocess.run(
            ["sudo", "-n", "-u", "postgres", "dropdb", "--if-exists", name],
            capture_output=True,
        )


def _exec_sql(dbname: str, sql: str) -> None:
    _sudo_pg("psql", "-d", dbname, "-v", "ON_ERROR_STOP=1", "-c", sql)


def _apply_schema(dbname: str) -> None:
    _sudo_pg("psql", "-d", dbname, "-v", "ON_ERROR_STOP=1", "-f", _SCHEMA_SQL_RELATIVE)


def _enum_labels(dbname: str, type_name: str) -> list[str]:
    result = _sudo_pg(
        "psql", "-d", dbname, "-t", "-A", "-c",
        "SELECT e.enumlabel FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid "
        f"WHERE t.typname = '{type_name}' ORDER BY e.enumsortorder",
    )
    return [line for line in result.stdout.splitlines() if line]


def _seed_pre_rename_state(dbname: str) -> None:
    _exec_sql(dbname, "CREATE EXTENSION IF NOT EXISTS pgcrypto")
    _exec_sql(dbname, _PRE_RENAME_REVIEWER_CATEGORY)
    _exec_sql(dbname, _PRE_RENAME_CRITIQUE_STATUS)
    _exec_sql(dbname, _PRE_RENAME_VERDICT_ENUM)


def test_renames_actually_fire_against_a_database_still_on_the_old_labels(throwaway_db):
    """The guard is only exercised on a database that predates the rename --
    a fresh `schema.sql` apply on an empty DB creates the enum with its final
    labels directly and never touches this branch at all. Seed the exact
    pre-#177/#138/PR-155 label sets, apply once, and confirm every rename
    actually lands."""
    _seed_pre_rename_state(throwaway_db)

    _apply_schema(throwaway_db)

    assert _enum_labels(throwaway_db, "reviewer_category") == [
        "measurement", "dgp", "causality", "size_and_variance",
        "missing_data", "outliers", "data_visualization",
    ]
    assert _enum_labels(throwaway_db, "critique_status") == [
        "in_progress", "complete", "partial_failure", "failed", "rate_limited",
    ]
    assert _enum_labels(throwaway_db, "verdict_enum") == [
        "good_to_go", "needs_revision", "walk_away",
    ]


def test_renames_are_idempotent_on_a_second_apply(throwaway_db):
    """schema.sql's own header promises the whole file is "safe to re-run".
    An unconditional `RENAME VALUE 'old' TO 'new'` would raise
    `undefined_object` the second time it runs (the old label no longer
    exists to rename) -- the `NOT EXISTS(new)` half of the guard is what
    prevents that. Applying twice must not raise and must leave the
    already-renamed labels untouched."""
    _seed_pre_rename_state(throwaway_db)

    _apply_schema(throwaway_db)
    _apply_schema(throwaway_db)  # must not raise CalledProcessError

    assert _enum_labels(throwaway_db, "reviewer_category") == [
        "measurement", "dgp", "causality", "size_and_variance",
        "missing_data", "outliers", "data_visualization",
    ]


def test_rename_guard_skips_safely_when_old_and_new_labels_already_coexist(throwaway_db):
    """The guard is `IF EXISTS(old) AND NOT EXISTS(new)`, not just
    `IF EXISTS(old)`. If a label were ever added out of band (a manual
    hotfix, a half-applied prior migration) so both old and new already
    coexist, an unconditional rename would raise `duplicate_object` ("...
    already exists"). Seed `reviewer_category` with `selection_bias` *and*
    `dgp` both already present, apply schema.sql, and confirm: no crash,
    `selection_bias` is left in place untouched (schema.sql's own comment:
    "Metadata-only: RENAME VALUE preserves existing critique_log/
    reviewer_log/user_feedback rows referencing the old labels" -- the guard
    choosing not to force a rename here is the documented behavior, not a
    bug), while the other two reviewer_category renames -- which don't have
    this coexistence -- still fire normally in the same apply."""
    _exec_sql(throwaway_db, "CREATE EXTENSION IF NOT EXISTS pgcrypto")
    _exec_sql(
        throwaway_db,
        "CREATE TYPE reviewer_category AS ENUM ("
        "'measurement','selection_bias','dgp','correlation_causation',"
        "'small_sample_high_variance','missing_data','outliers','data_visualization')",
    )

    _apply_schema(throwaway_db)  # must not raise CalledProcessError

    labels = _enum_labels(throwaway_db, "reviewer_category")
    assert "selection_bias" in labels and "dgp" in labels
    assert "causality" in labels and "correlation_causation" not in labels
    assert "size_and_variance" in labels and "small_sample_high_variance" not in labels
