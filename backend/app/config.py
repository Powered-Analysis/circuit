from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "postgresql://circuit:circuit@localhost:5432/circuit"
    # Static Anthropic key. Used for local dev and as a fallback. Leave UNSET in
    # production when using Workload Identity Federation (WIF) — a set
    # ANTHROPIC_API_KEY, even empty, shadows federation. See app/llm_client.py
    # and docs/engineering/deploy-runbook.md.
    anthropic_api_key: str = ""

    # Fly OIDC audience minted for WIF (must equal the federation rule's audience
    # matcher, if it sets one). Read by app/fly_oidc.py; override with
    # FLY_OIDC_AUDIENCE. Only used in WIF mode on Fly.
    fly_oidc_audience: str = "https://api.anthropic.com"

    # Phase 3 — Supabase
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_secret_key: str = ""
    supabase_storage_bucket: str = "submission-attachments"
    supabase_reports_bucket: str = "reports"

    # Local-dev-only: skip Supabase token verification and use a fixed synthetic
    # user (see app/auth.py). Defaults False so a forgotten env var never opens a
    # hole in production.
    auth_dev_bypass: bool = False

    # Reviewer config
    reviewer_model: str = "claude-opus-4-8"
    reviewer_timeout_seconds: int = 120
    # Adaptive-thinking effort for the seven critique reviewers. Medium, not high:
    # on the 2026-09-14 staging smoke test (18 reports) successful high-effort
    # calls had p50 73 s / p90 103 s / p99 118 s against the 120 s timeout, and
    # 14 of 18 reports lost at least one reviewer to the tail (issue #253).
    reviewer_effort: str = "medium"
    # The Phase 1 context reviewer runs at medium too (Nicky, 2026-09-14): the
    # gate classifies and extracts rather than deliberates, it is the most
    # deterministic call in the pipeline, and Phase 1 is serial, so its ~40-50 s
    # at high was all user wall-clock. Reliability of the gate is covered by the
    # post-timeout fallback below, not by effort. Borderline gate inputs (a
    # prompt with an analysis under it, mixed-language memos, table-only
    # submissions) are a PRD 7 eval-harness item.
    context_reviewer_effort: str = "medium"
    # Effort used for the single retry after a *timeout* (api_error/schema_error
    # retries reuse the normal effort). Retrying the identical call after a
    # timeout almost always timed out again; a cheaper pass returns a thinner
    # lane instead of an unavailable one. See dispatcher._run_reviewer_with_timeout.
    reviewer_fallback_effort: str = "low"
    chat_model: str = "claude-sonnet-4-6"

    # PRD 11 — dev alerting via a Slack incoming webhook. Unset = alerting off
    # (the notifier no-ops), mirroring the Supabase "unconfigured -> skip" pattern.
    slack_webhook_url: str = ""
    # Globally mute alerts during known-noisy periods (load tests, fault injection),
    # PRD 11 Mute/Tuning Control. Change applies on redeploy.
    alerts_muted: bool = False
    # Rolling dedup window for normal-priority alerts, in seconds (PRD 11 default 5 min).
    alert_throttle_window_seconds: int = 300

    # Path to the built frontend SPA (see frontend/README.md). Empty string
    # falls back to the repo-root-relative frontend/dist — see app/main.py.
    frontend_dist_dir: str = ""

    # Comma-separated list of origins allowed by CORS. Defaults to the prod
    # frontend origin — the app itself lives at beta.getcircuit.app, while
    # getcircuit.app / www.getcircuit.app serve the separate Framer landing
    # page and never call this API — fail-closed rather than "*". In prod the
    # SPA is served same-origin (see app/main.py), so this mainly guards
    # against other sites' JS calling the API; it's defense-in-depth, not the
    # primary access control. Local, cross-origin dev (the Vite dev server or
    # the file:// test harness) must widen this via the CORS_ALLOWED_ORIGINS
    # env var — see backend/.env.example.
    cors_allowed_origins: str = "https://beta.getcircuit.app"

    @property
    def cors_allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]


settings = Settings()
