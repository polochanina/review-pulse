"""Runtime settings, env-driven. Defaults give a zero-config local run (SQLite file, Anthropic API)."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- storage
    database_url: str = f"sqlite:///{(ROOT / 'local' / 'demo.db').as_posix()}"

    # --- LLM
    fast_model: str = "claude-haiku-5-5"  # tagging
    smart_model: str = "claude-sonnet-5-5"  # agent, reports, reply drafts

    # --- data sources
    outscraper_api_key: str | None = None
    places_file: Path = ROOT / "config" / "places.yaml"
    data_dir: Path = ROOT / "data"  # data/raw (real, git-ignored) and data/fixtures (synthetic)

    # --- API URL (used by the UI; main.py serves the API on its port)
    # Not "localhost": Windows tries ::1 first and waits about 2 s on every call, as the API is IPv4 only.
    api_url: str = "http://127.0.0.1:8000"

    # Freeze "now" for reproducible evals/tests (ISO date). Empty = real clock.
    as_of: str | None = None

    # Public online demo: shared data is read-only (no imports, no review edits) and AI features need
    # the visitor's own Anthropic key (the server holds none).
    public_demo: bool = False

    def now(self) -> datetime:
        """Naive UTC 'now' (all timestamps are stored as naive UTC so SQLite behaves predictably)."""
        if self.as_of:
            return datetime.fromisoformat(self.as_of).replace(tzinfo=None)
        return datetime.now(UTC).replace(tzinfo=None)


@lru_cache
def get_settings() -> Settings:
    # Export .env to os.environ too: SDKs (Anthropic, Langfuse) read credentials from the environment.
    load_dotenv(Path.cwd() / ".env")
    load_dotenv(ROOT / ".env")
    return Settings()
