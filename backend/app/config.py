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
    chat_model: str = "claude-sonnet-4-6"

    # Path to the built frontend SPA (see frontend/README.md). Empty string
    # falls back to the repo-root-relative frontend/dist — see app/main.py.
    frontend_dist_dir: str = ""


settings = Settings()
