"""What can be set while ELSEWHERE runs. Each takes effect at once, and is kept in the archive's database."""
from typing import Literal

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from services.settings import Settings

LAYERS = {"auto": 99, "gpu": 99, "cpu": 0}


class Preferences(BaseModel):
    """Whatever is None is as `.env` says."""

    model_config = ConfigDict(extra="forbid")

    model: str | None = Field(None, pattern=r"^[A-Za-z0-9][\w./-]{0,80}(:[\w.-]{1,40})?$")
    # auto and gpu both begin on the GPU. auto also goes back to it by itself after a failure, gpu never leaves it.
    inference: Literal["auto", "gpu", "cpu"] | None = None
    context: Literal[2048, 4096, 8192] | None = None
    idle_minutes: int | None = Field(None, ge=1, le=240)
    write_ahead: int | None = Field(None, ge=0, le=5)
    memory_tight_mb: int | None = Field(None, ge=0, le=64000)
    world_days: float | None = Field(None, ge=0, le=365)
    # Whether somebody has been shown around. It is asked once for each archive.
    welcomed: bool | None = None


class Kept:
    """The preferences, and those who have to be told of a change."""

    def __init__(self, archive, settings: Settings):
        self.archive, self.settings, self.now = archive, settings, Preferences()

    def read(self) -> Preferences:
        with self.archive.pool.connection() as db:
            rows = {row["key"]: row["value"] for row in db.execute("SELECT key, value FROM preferences")}
        known = {key: value for key, value in rows.items() if key in Preferences.model_fields}
        try:
            self.now = Preferences(**known)
        except ValueError:  # from another version. Better the usual than nothing
            self.now = Preferences()
        return self.now

    def change(self, wanted: Preferences) -> Preferences:
        """Sets what is given and leaves the rest. None goes back to what `.env` says."""
        with self.archive.pool.connection() as db:
            for key in wanted.model_fields_set:
                value = getattr(wanted, key)
                if value is None:
                    db.execute("DELETE FROM preferences WHERE key = %s", (key,))
                else:
                    db.execute("INSERT INTO preferences VALUES (%s, %s) ON CONFLICT (key) DO UPDATE SET value = excluded.value", (key, Jsonb(value)))
        return self.read()

    def effective(self) -> dict:
        """What holds now, whoever said so."""
        usual, now = self.settings, self.now
        return {"model": now.model or usual.weaver_model, "inference": now.inference or ("cpu" if usual.ollama_gpu_layers == 0 else "auto"),
                "context": now.context or usual.ollama_num_ctx, "idle_minutes": now.idle_minutes or _minutes(usual.ollama_keep_alive),
                "write_ahead": usual.prefetch_pages if now.write_ahead is None else now.write_ahead,
                "memory_tight_mb": usual.memory_tight_mb if now.memory_tight_mb is None else now.memory_tight_mb,
                "world_days": usual.chronos_pace if now.world_days is None else now.world_days, "welcomed": bool(now.welcomed)}

    def apply(self, state) -> None:
        """`state` is that of the application."""
        now = self.effective()
        if hasattr(state.model, "configure"):
            state.model.configure(now["model"] if self.now.model else None, now["inference"], now["context"], f"{now['idle_minutes']}m")
        state.desk.write_ahead(now["write_ahead"])
        state.keeper.tight_mb = now["memory_tight_mb"]
        state.chronos.pace = now["world_days"]


def _minutes(keep_alive: str) -> int:
    number, unit = int("".join(filter(str.isdigit, keep_alive)) or 15), keep_alive[-1:]
    return max(1, number // 60 if unit == "s" else number * 60 if unit == "h" else number)
