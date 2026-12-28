"""
Application settings.

Every setting is read from environment variables (or a `.env` file), so the
same code runs unchanged on a laptop, inside Docker, in CI and on a VM.
Only the values change, never the code.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configurable values for the app, with safe defaults for local development."""

    # --- General ---
    app_name: str = "TaskFlow"
    environment: str = "development"  # development | production

    # --- Database ---
    # Any SQLAlchemy URL works, for example:
    #   PostgreSQL: postgresql+psycopg2://user:pass@host:5432/taskflow
    #   MySQL:      mysql+pymysql://user:pass@host:3306/taskflow
    #   SQLite:     sqlite:///./taskflow.db   (default, no server needed)
    database_url: str = "sqlite:///./taskflow.db"

    # --- Authentication (JWT) ---
    jwt_secret_key: str = "change-me-in-production-to-a-long-random-string"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 8 * 60  # one working day

    # --- CORS: which frontend addresses may call the API (comma-separated) ---
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://localhost"

    # --- First admin, created automatically on first start-up ---
    first_admin_name: str = "System Admin"
    first_admin_email: str = "admin@company.com"
    first_admin_password: str = "Admin@123"

    # --- AI helper (optional) ---
    # Leave OLLAMA_URL empty to use the built-in rule-based parser (works offline, no setup).
    # To use a local LLM: install Ollama, run `ollama pull llama3.2`, then set
    #   OLLAMA_URL=http://localhost:11434            (backend running on your machine)
    #   OLLAMA_URL=http://host.docker.internal:11434 (backend running in Docker)
    ollama_url: str = ""
    ollama_model: str = "llama3.2"
    ollama_timeout_seconds: int = 20

    # --- Demo data: sample employees, projects and tasks for a quick demo ---
    seed_demo_data: bool = False

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        """Turn the comma-separated CORS string into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return one shared Settings object (read from the environment only once)."""
    return Settings()
