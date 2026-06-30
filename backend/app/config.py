from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "postgresql://circuit:circuit@localhost:5432/circuit"
    anthropic_api_key: str = ""

    # Phase 3 — Supabase
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""

    # Reviewer config
    reviewer_model: str = "claude-opus-4-8"
    reviewer_timeout_seconds: int = 120
    chat_model: str = "claude-sonnet-4-6"


settings = Settings()
