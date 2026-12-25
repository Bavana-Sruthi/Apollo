"""Turns text into vectors, so that things can be found by what they mean.

This is a table of word vectors (https://huggingface.co/minishlab/potion-base-8M, MIT licence), not a
model that has to be run. A text is the average of its words. The file stays on disk and only the rows
that are looked up are read, so it takes a few MB of memory, no GPU, and never makes Ollama
unload the model that writes pages. Plain Python is fast enough for this, and numpy would set aside
hundreds of MB.
"""
import json
import mmap
import re
import sys
import unicodedata
from array import array
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import httpx

from services.settings import ROOT

SIZE = 256
FOLDER = ROOT / "apps" / "nexus" / ".vectors"
SOURCE = "https://huggingface.co/minishlab/potion-base-8M/resolve/bf8b056651a2c21b8d2565580b8569da283cab23/"
FILES = {"model.safetensors": "f65d0f325faadc1e121c319e2faa41170d3fa07d8c89abd48ca5358d9a223de2", "tokenizer.json": "e67e803f624fb4d67dea1c730d06e1067e1b14d830e2c2202569e3ef0f70bb50"}


class Meaning:
    def __init__(self, folder: Path = FOLDER):
        self.folder = folder
        self._words: dict[str, int] | None = None
        self._table: memoryview | None = None
        self.of = lru_cache(1024)(self._of)  # the same facts are compared with every query

    def ready(self) -> bool:
        """Whether the table is here. Without it, search goes by words alone."""
        return all((self.folder / name).exists() for name in FILES)

    def _open(self) -> None:
        words = json.loads((self.folder / "tokenizer.json").read_text(encoding="utf-8"))["model"]["vocab"]
        path = self.folder / "model.safetensors"
        with path.open("rb") as file:
            length = int.from_bytes(file.read(8), "little")
            start, end = (8 + length + offset for offset in json.loads(file.read(length))["embeddings"]["data_offsets"])
            self._table = memoryview(mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ))[start:end]
        self._words = words

    def _of(self, text: str) -> array | None:
        """A vector of length 1, or None if no word of the text is known."""
        if self._words is None:
            if not self.ready():
                return None
            self._open()
        rows = [row for word in split(text) for row in self._pieces(word)]
        if not rows:
            return None
        total = [sum(column) for column in zip(*map(self._row, rows))]
        size = sum(value * value for value in total) ** 0.5
        return array("f", (value / size for value in total)) if size else None

    def _row(self, row: int) -> array:
        at = row * SIZE * 4
        return array("f", self._table[at:at + SIZE * 4].tobytes())

    def _pieces(self, word: str) -> list[int]:
        """The longest known pieces that make up a word (WordPiece), or nothing if there are none."""
        rows, at = [], 0
        while at < len(word):
            for end in range(len(word), at, -1):
                row = self._words.get(("##" if at else "") + word[at:end])
                if row is not None:
                    rows.append(row)
                    at = end
                    break
            else:
                return []
        return rows


def split(text: str) -> list[str]:
    plain = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")
    return [word for word in re.findall(r"[^\W_]+|[^\w\s]|_", plain) if len(word) <= 100]


@lru_cache
def meaning() -> Meaning:
    return Meaning()


def fetch(folder: Path = FOLDER) -> None:
    """Downloads the table once. After that, nothing here needs the internet."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        if (folder / name).exists():
            continue
        part, seen = folder / f"{name}.part", sha256()
        with httpx.stream("GET", SOURCE + name, follow_redirects=True, timeout=60) as answer, part.open("wb") as file:
            answer.raise_for_status()
            for piece in answer.iter_bytes():
                seen.update(piece)
                file.write(piece)
        if seen.hexdigest() != expected:
            part.unlink()
            raise RuntimeError(f"{name} is not the file that was expected.")
        part.replace(folder / name)


if __name__ == "__main__":  # python -m services.meaning
    fetch()
    sys.exit(not Meaning().ready())
