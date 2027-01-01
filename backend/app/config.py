"""Application configuration loaded from environment variables / backend/.env."""

from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed runtime settings for GlassBox Equity Phase 1."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    sec_user_agent: str = ""
    fred_api_key: str = ""
    db_path: str = "data/glassbox.db"
    sec_cache_dir: str = "data/sec_cache"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    sec_max_requests_per_sec: float = 8.0
    sec_ticker_cache_ttl_hours: int = 24
    http_timeout_seconds: float = 30.0

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in (self.cors_origins or "").split(",") if o.strip()]
        return origins or ["http://localhost:3000", "http://127.0.0.1:3000"]

    @property
    def resolved_db_path(self) -> Path:
        p = Path(self.db_path)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    @property
    def resolved_sec_cache_dir(self) -> Path:
        p = Path(self.sec_cache_dir)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    def validate_sec_user_agent(self) -> str:
        """Return validated SEC User-Agent or raise a loud ValueError."""
        ua = (self.sec_user_agent or "").strip()
        if not ua:
            raise ValueError(
                "SEC_USER_AGENT is required for SEC EDGAR requests. "
                "Set it in backend/.env using the format 'GlassBoxEquity email@domain.com'."
            )
        if "your-email@example.com" in ua.lower() or "example.com" in ua.lower():
            raise ValueError(
                f"SEC_USER_AGENT appears to be a placeholder ({ua!r}). "
                "Replace it in backend/.env with a real contact email, e.g. 'GlassBoxEquity you@yourdomain.com'."
            )
        if "@" not in ua or " " not in ua:
            raise ValueError(
                f"SEC_USER_AGENT ({ua!r}) must follow SEC format 'AppName contact@domain.com'."
            )
        return ua


settings = Settings()
