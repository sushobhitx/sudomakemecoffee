from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Supabase & PostgreSQL (validated at API startup)
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_service_role_key: str | None = None
    database_url: str | None = None

    # Google Gemini API
    gemini_api_key: str | None = None
    gemini_generation_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-2"
    gemini_embedding_dimensions: int = 1536

    # Comma-separated in .env; use `cors_origins` for the parsed list.
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    mwi_sqlite_path: str = "data/mwi_dataset/database/mwi_enterprise.db"

    @computed_field
    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]

    @staticmethod
    def _require_non_empty(value: str | None, name: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned or cleaned.startswith("<your-") or "<your-" in cleaned:
            raise ValueError(f"Missing or invalid required setting: {name}")
        return cleaned

    def require_gemini_api_key(self) -> str:
        """Return validated GEMINI_API_KEY or raise ValueError."""
        return self._require_non_empty(self.gemini_api_key, "GEMINI_API_KEY")

    def require_database_url(self) -> str:
        """Return validated DATABASE_URL or raise ValueError."""
        return self._require_non_empty(self.database_url, "DATABASE_URL")

    def require_supabase_auth(self) -> tuple[str, str, str]:
        """Return validated (SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY)."""
        return (
            self._require_non_empty(self.supabase_url, "SUPABASE_URL"),
            self._require_non_empty(self.supabase_anon_key, "SUPABASE_ANON_KEY"),
            self._require_non_empty(
                self.supabase_service_role_key, "SUPABASE_SERVICE_ROLE_KEY"
            ),
        )


settings = Settings()
