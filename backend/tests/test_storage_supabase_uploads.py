"""
`app/storage.py` -- Supabase Storage upload/delete/fetch helpers (PRD 9a/9b,
XC-10) -- falsifying tests written from spec and the module's own documented
contracts, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd9_data_logging_privacy.md:
  - "the user-facing report is assembled from the seven `reviewer_log` rows
    and persisted as a pre-rendered HTML page in Supabase Storage (XC-1 /
    XC-10)"
  - Data deletion (Q9-1/Q9-2): "everything except my email" includes "Storage
    files (uploaded attachments and the pre-rendered report HTML)", via a
    server-side `delete_user_data(user_id)` that must not be blocked by a
    Storage outage.
  - Retention scrub (90 days): "delete the Storage files, null `storage_url`
    and `original_filename`" for attachments; report HTML is untouched by the
    scrub, "removed only by full data/account deletion" -- i.e. deletion of
    the report artifact is a distinct, deliberate action from the routine
    scrub, and either path assumes the delete call itself is safe to invoke
    unconditionally.

There is no single closing issue for this module -- it predates the
per-cycle-issue convention (PRD 9a's Supabase Storage component). This is
spec-derived backlog coverage (docs/team/sdet.md's "First runs (backfill)"
mode, applied to a fresh gap found on a night with no new merges -- see
issue #43): every other test that touches this module
(`test_data_deletion.py`) mocks the entire `app.storage` module at the
function-call boundary, so `storage.py`'s own HTTP request-building and
error-handling logic -- the module's own documented invariants below -- has
had zero direct test coverage anywhere in the suite before this file:

  - `upload_attachment` / `upload_report_html`: "Returns None (never raises)
    on any failure" -- unconfigured Supabase, a transport failure, or a
    non-2xx response must all degrade to `None`, never propagate an
    exception, since (per each docstring) "the review already runs off the
    in-memory bytes the dispatcher holds" and must not be interrupted by a
    failed durable copy.
  - `_delete_object` (backing `delete_attachment` / `delete_report_html`):
    "Returns False (never raises) when Storage is unconfigured or the delete
    fails" and "A 404 is treated as success -- an already-gone object still
    satisfies 'it's gone'" -- both load-bearing for `delete_user_data` never
    being blocked by Storage state.
  - `fetch_report_html`: returns `None` on 404/failure/unconfigured, mirroring
    the same never-raise contract for the report-recovery read path.

Mocked at the `httpx.AsyncClient` boundary (the external call in every
function here), never deeper -- the same convention `test_auth_access_control.py`
established for this module's sibling external-call surface.
"""
from __future__ import annotations

from uuid import uuid4

import httpx
import pytest

from app import storage as storage_mod


# ── _safe_filename: pure sanitization logic ────────────────────────────────


def test_safe_filename_passes_through_already_safe_names():
    assert storage_mod._safe_filename("report-v2.final_draft.csv") == "report-v2.final_draft.csv"


def test_safe_filename_replaces_unsafe_characters_with_underscore():
    assert storage_mod._safe_filename("my report (v2)!.csv") == "my_report_v2_.csv"


def test_safe_filename_strips_leading_and_trailing_underscores():
    assert storage_mod._safe_filename("  weird/path\\name.csv") == "weird_path_name.csv"


def test_safe_filename_falls_back_to_file_when_fully_sanitized_away():
    assert storage_mod._safe_filename("///???***") == "file"


# ── shared fake httpx.AsyncClient ───────────────────────────────────────────


class _FakeResponse:
    def __init__(self, status_code: int, text: str = ""):
        self.status_code = status_code
        self.text = text


class _FakeAsyncClient:
    def __init__(self, response=None, exc: Exception | None = None, recorder: list | None = None):
        self._response = response
        self._exc = exc
        self._recorder = recorder

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    async def _dispatch(self, method, url, **kwargs):
        if self._recorder is not None:
            self._recorder.append((method, url, kwargs))
        if self._exc is not None:
            raise self._exc
        return self._response

    async def post(self, url, **kwargs):
        return await self._dispatch("post", url, **kwargs)

    async def delete(self, url, **kwargs):
        return await self._dispatch("delete", url, **kwargs)

    async def get(self, url, **kwargs):
        return await self._dispatch("get", url, **kwargs)


def _install_fake_client(monkeypatch, *, response=None, exc=None, recorder=None):
    monkeypatch.setattr(
        storage_mod.httpx,
        "AsyncClient",
        lambda timeout=None: _FakeAsyncClient(response=response, exc=exc, recorder=recorder),
    )


def _configure_supabase(monkeypatch, *, url="https://proj.supabase.co", secret="s3cr3t"):
    monkeypatch.setattr(storage_mod.settings, "supabase_url", url)
    monkeypatch.setattr(storage_mod.settings, "supabase_secret_key", secret)
    monkeypatch.setattr(storage_mod.settings, "supabase_storage_bucket", "submission-attachments")
    monkeypatch.setattr(storage_mod.settings, "supabase_reports_bucket", "reports")


def _fail_if_called(monkeypatch):
    """Install a client whose methods raise if invoked, to assert the
    unconfigured short-circuit never reaches the network at all."""

    class _Explosive:
        async def __aenter__(self):
            raise AssertionError("httpx.AsyncClient must not be constructed when unconfigured")

    monkeypatch.setattr(storage_mod.httpx, "AsyncClient", lambda timeout=None: _Explosive())


# ── upload_attachment ────────────────────────────────────────────────────


async def test_upload_attachment_returns_none_when_supabase_unconfigured(monkeypatch):
    monkeypatch.setattr(storage_mod.settings, "supabase_url", "")
    monkeypatch.setattr(storage_mod.settings, "supabase_secret_key", "")
    _fail_if_called(monkeypatch)

    result = await storage_mod.upload_attachment(uuid4(), 0, "data.csv", b"a,b\n1,2", "text/csv")

    assert result is None


async def test_upload_attachment_returns_key_on_201(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, response=_FakeResponse(201))
    request_id = uuid4()

    result = await storage_mod.upload_attachment(request_id, 2, "data.csv", b"x", "text/csv")

    assert result == f"{request_id}/2_data.csv"


async def test_upload_attachment_sanitizes_filename_in_key(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, response=_FakeResponse(200))
    request_id = uuid4()

    result = await storage_mod.upload_attachment(request_id, 0, "my file (1).csv", b"x", "text/csv")

    assert result == f"{request_id}/0_my_file_1_.csv"


async def test_upload_attachment_sends_expected_headers_and_body(monkeypatch):
    _configure_supabase(monkeypatch, secret="the-secret-key")
    recorder: list = []
    _install_fake_client(monkeypatch, response=_FakeResponse(200), recorder=recorder)

    await storage_mod.upload_attachment(uuid4(), 0, "data.csv", b"raw-bytes", "text/csv")

    assert len(recorder) == 1
    _method, url, kwargs = recorder[0]
    assert "submission-attachments" in url
    assert kwargs["content"] == b"raw-bytes"
    headers = kwargs["headers"]
    assert headers["apikey"] == "the-secret-key"
    assert headers["Authorization"] == "Bearer the-secret-key"
    assert headers["Content-Type"] == "text/csv"
    assert headers["x-upsert"] == "true"


async def test_upload_attachment_returns_none_on_non_2xx_status(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, response=_FakeResponse(500))

    result = await storage_mod.upload_attachment(uuid4(), 0, "data.csv", b"x", "text/csv")

    assert result is None


async def test_upload_attachment_returns_none_never_raises_on_transport_failure(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, exc=httpx.ConnectError("connection refused"))

    result = await storage_mod.upload_attachment(uuid4(), 0, "data.csv", b"x", "text/csv")

    assert result is None


# ── upload_report_html ──────────────────────────────────────────────────


async def test_upload_report_html_returns_none_when_unconfigured(monkeypatch):
    monkeypatch.setattr(storage_mod.settings, "supabase_url", "")
    monkeypatch.setattr(storage_mod.settings, "supabase_secret_key", "")
    _fail_if_called(monkeypatch)

    result = await storage_mod.upload_report_html(uuid4(), "<html></html>")

    assert result is None


async def test_upload_report_html_returns_key_on_success(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, response=_FakeResponse(200))
    request_id = uuid4()

    result = await storage_mod.upload_report_html(request_id, "<html></html>")

    assert result == f"{request_id}.html"


async def test_upload_report_html_returns_none_on_failure_status(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, response=_FakeResponse(403))

    result = await storage_mod.upload_report_html(uuid4(), "<html></html>")

    assert result is None


async def test_upload_report_html_never_raises_on_transport_failure(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, exc=httpx.ConnectTimeout("timed out"))

    result = await storage_mod.upload_report_html(uuid4(), "<html></html>")

    assert result is None


# ── delete_attachment / delete_report_html (_delete_object) ────────────────


async def test_delete_attachment_returns_false_when_unconfigured(monkeypatch):
    monkeypatch.setattr(storage_mod.settings, "supabase_url", "")
    monkeypatch.setattr(storage_mod.settings, "supabase_secret_key", "")
    _fail_if_called(monkeypatch)

    result = await storage_mod.delete_attachment("some/key.csv")

    assert result is False


async def test_delete_attachment_returns_true_on_200(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, response=_FakeResponse(200))

    result = await storage_mod.delete_attachment("some/key.csv")

    assert result is True


async def test_delete_object_treats_404_as_success(monkeypatch):
    """`_delete_object`'s own docstring: "A 404 is treated as success -- an
    already-gone object still satisfies 'it's gone'.\""""
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, response=_FakeResponse(404))

    result = await storage_mod.delete_report_html(uuid4())

    assert result is True


async def test_delete_object_returns_false_on_other_failure_status(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, response=_FakeResponse(500))

    result = await storage_mod.delete_attachment("some/key.csv")

    assert result is False


async def test_delete_object_returns_false_never_raises_on_transport_failure(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, exc=httpx.ConnectError("connection refused"))

    result = await storage_mod.delete_attachment("some/key.csv")

    assert result is False


async def test_delete_report_html_uses_request_id_html_key(monkeypatch):
    _configure_supabase(monkeypatch)
    recorder: list = []
    _install_fake_client(monkeypatch, response=_FakeResponse(200), recorder=recorder)
    request_id = uuid4()

    await storage_mod.delete_report_html(request_id)

    assert len(recorder) == 1
    _method, url, _kwargs = recorder[0]
    assert url.endswith(f"/{request_id}.html")
    assert "/reports/" in url


# ── fetch_report_html ────────────────────────────────────────────────────


async def test_fetch_report_html_returns_none_when_unconfigured(monkeypatch):
    monkeypatch.setattr(storage_mod.settings, "supabase_url", "")
    monkeypatch.setattr(storage_mod.settings, "supabase_secret_key", "")
    _fail_if_called(monkeypatch)

    result = await storage_mod.fetch_report_html(uuid4())

    assert result is None


async def test_fetch_report_html_returns_text_on_200(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, response=_FakeResponse(200, text="<html>report</html>"))

    result = await storage_mod.fetch_report_html(uuid4())

    assert result == "<html>report</html>"


async def test_fetch_report_html_returns_none_on_404(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, response=_FakeResponse(404))

    result = await storage_mod.fetch_report_html(uuid4())

    assert result is None


async def test_fetch_report_html_returns_none_never_raises_on_transport_failure(monkeypatch):
    _configure_supabase(monkeypatch)
    _install_fake_client(monkeypatch, exc=httpx.ConnectError("connection refused"))

    result = await storage_mod.fetch_report_html(uuid4())

    assert result is None
