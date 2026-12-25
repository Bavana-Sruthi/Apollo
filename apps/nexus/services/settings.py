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
    ollama_num_ctx: int = Field(4096, ge=2048)
    # Layers to put on the GPU. More than the model has means all of them. If they do not
    # fit, Ollama is left to decide, and after that the processor does the work.
    ollama_gpu_layers: int = 99
    ollama_keep_alive: str = "15m"
    ollama_timeout_seconds: float = 300
    # Only used by the optional anthropic provider.
    anthropic_api_key: str = ""
    daily_spend_cap_usd: float = 1.00
    # "content": the model writes words and LOOM lays them out. "html": the model writes
    # the whole page, which takes several times longer and needs OLLAMA_NUM_CTX=8192.
    page_format: Literal["content", "html"] = "content"
    # How many links of the page being read to write ahead of time. 0 turns it off.
    prefetch_pages: int = Field(2, ge=0)
    prefetch_delay_seconds: float = 2
    # Below this much free memory, in MB, writing ahead stops. 0 means a tenth of what the
    # computer has. Below half of it, the model is unloaded whenever nobody is waiting.
    memory_tight_mb: int = Field(0, ge=0)
    # World days that pass in one real day in a universe found from now on. 0 leaves time standing
    # still. Each universe can be set otherwise from its chronicle.
    chronos_pace: float = Field(24, ge=0, le=365)
    # What the multiverse grows from. Left out, it is chosen once and kept in the archive.
    multiverse_seed: int | None = None
    # How long a request waits for a page before answering with its progress.
    visit_wait_seconds: float = 10
    # Where the interface runs during development. Otherwise NEXUS serves it itself, from `interface`.
    browser_origin: str = "http://localhost:3000"
    interface: Path = ROOT / "apps" / "browser" / "out"
    # Where backups go.
    backups: Path = ROOT / "backups"
    # Where the launcher writes its logs. NEXUS only says where they are.
    logs: Path = ROOT / ".run"
    # Other names NEXUS answers to, such as that of a container. As JSON: ["nexus"]
    also_known_as: list[str] = []
    # Test runs only: writes placeholder pages without calling a model.
    nexus_fake_model: bool = False


settings = Settings()
