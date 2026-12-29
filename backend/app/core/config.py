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
    app_name: str = "Kairo"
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

    # --- Attachments (files on projects and tasks) ---
    upload_dir: str = "uploads"  # folder for uploaded files; a Docker volume in production
    max_upload_mb: int = 10  # largest file allowed, in megabytes

    # --- Nutanix Prism Central integration (optional) ---
    # Leave PRISM_URL empty for DEMO MODE: realistic sample alerts and runbooks, no cluster needed.
    # Real mode: PRISM_URL=https://172.16.0.252:9440 plus a service account that can read alerts
    # and run runbooks. Prism usually has a self-signed certificate, hence PRISM_VERIFY_SSL=false.
    prism_url: str = ""
    prism_username: str = ""
    prism_password: str = ""
    prism_verify_ssl: bool = False
    prism_timeout_seconds: int = 20
    prism_alerts_path: str = "/api/monitoring/v4.0/serviceability/alerts"  # change if your PC uses v4.0.b1
    prism_sync_minutes: int = 2  # how often new alerts are pulled in (0 = only when "Sync now" is clicked)
    prism_clusters_path: str = "/api/clustermgmt/v4.0/config/clusters"  # cluster health card
    prism_vms_path: str = "/api/vmm/v4.0/ahv/config/vms"  # VM totals on the cluster health card

    # Microsoft Teams (optional). A channel's incoming-webhook or Workflows URL; empty = off.
    teams_webhook_url: str = ""
    teams_min_severity: str = "warning"  # post Nutanix alerts at this severity or worse: critical | warning | info
    public_url: str = ""  # Kairo's address people open, e.g. http://172.16.8.33 (for "Open in Kairo" links)

    # --- Demo data: sample employees, projects and tasks for a quick demo ---
    seed_demo_data: bool = False

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def prism_demo_mode(self) -> bool:
        """True when no Prism Central is configured: the integration uses sample data."""
        return not self.prism_url

    @property
    def cors_origin_list(self) -> list[str]:
        """Turn the comma-separated CORS string into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return one shared Settings object (read from the environment only once)."""
    return Settings()
