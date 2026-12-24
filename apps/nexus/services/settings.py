from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = "postgresql://elsewhere:elsewhere@127.0.0.1:5432/elsewhere"
    anthropic_api_key: str = ""
    daily_spend_cap_usd: float = 1.00
    weaver_model: str = "claude-sonnet-5-6"
    canon_model: str = "claude-haiku-5-5"
    browser_origin: str = "http://localhost:3000"
    # Test runs only: writes placeholder pages without calling a model.
    nexus_fake_model: bool = False


settings = Settings()
