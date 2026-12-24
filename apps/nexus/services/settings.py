from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = "postgresql://elsewhere:elsewhere@127.0.0.1:5432/elsewhere"
    model_provider: Literal["ollama", "anthropic"] = "ollama"
    weaver_model: str = "qwen3:4b"
    canon_model: str = "qwen3:4b"
    model_attempts: int = Field(2, ge=1)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_num_ctx: int = Field(8192, ge=8192)
    ollama_timeout_seconds: float = 300
    # Only used by the optional anthropic provider.
    anthropic_api_key: str = ""
    daily_spend_cap_usd: float = 1.00
    # How long a request waits for a page before answering with its progress.
    visit_wait_seconds: float = 10
    browser_origin: str = "http://localhost:3000"
    # Test runs only: writes placeholder pages without calling a model.
    nexus_fake_model: bool = False


settings = Settings()
