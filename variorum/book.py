"""A book directory: the settings in book.toml and where each file goes."""

import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

PROVIDER = "openrouter:"
TEXT_KEYS = ("identifier", "headword_language", "gloss_language", "script", "notes")
KEYS = {*TEXT_KEYS, "body_leaves", "parts_of_speech", "readers"}


class BookError(Exception):
    """A book directory that cannot be used as it stands."""


@dataclass(frozen=True)
class Reader:
    name: str
    model: str
    reasoning: str | None

    @property
    def vendor(self) -> str:
        return self.model.removeprefix(PROVIDER).split("/")[0]


@dataclass(frozen=True)
class Book:
    root: Path
    identifier: str
    headword_language: str
    gloss_language: str
    script: str
    notes: str
    leaves: range
    parts_of_speech: tuple[str, ...]
    readers: tuple[Reader, ...]

    def image(self, leaf: int) -> Path:
        return self.root / "images" / f"n{leaf:04d}.jpg"

    def reading(self, reader: str, leaf: int) -> Path:
        return self.root / "readings" / reader / f"n{leaf:04d}.json"

    def page(self, leaf: int) -> Path:
        return self.root / "pages" / f"n{leaf:04d}.json"

    def link(self, leaf: int) -> str:
        return f"https://archive.org/details/{self.identifier}/page/n{leaf}"


def _reader(name: str, table: dict) -> Reader:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise BookError(f"reader {name!r}: use letters, digits, - and _; the name is a directory")
    if unknown := table.keys() - {"model", "reasoning"}:
        raise BookError(f"reader {name}: unknown keys {', '.join(sorted(unknown))}")
    model = table.get("model", "")
    if not re.fullmatch(rf"{PROVIDER}[^/]+/.+", model):
        raise BookError(f"reader {name}: model must be {PROVIDER}<vendor>/<model>, not {model!r}")
    return Reader(name, model, table.get("reasoning"))


def _leaves(value: list) -> range:
    if (
        len(value) != 2
        or not all(isinstance(n, int) for n in value)
        or not 0 <= value[0] <= value[1]
    ):
        raise BookError(f"body_leaves must be [first, last], not {value!r}")
    return range(value[0], value[1] + 1)


def load(root: Path) -> Book:
    path = root / "book.toml"
    try:
        settings = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise BookError(f"{path}: {error}") from error
    if missing := KEYS - settings.keys():
        raise BookError(f"{path}: missing {', '.join(sorted(missing))}")
    if unknown := settings.keys() - KEYS:
        raise BookError(f"{path}: unknown keys {', '.join(sorted(unknown))}")
    readers = tuple(_reader(name, table) for name, table in settings["readers"].items())
    if len({reader.vendor for reader in readers}) < 2:
        raise BookError(f"{path}: readers must come from at least two vendors to agree on anything")
    return Book(
        root=root,
        leaves=_leaves(settings["body_leaves"]),
        parts_of_speech=tuple(settings["parts_of_speech"]),
        readers=readers,
        **{key: settings[key] for key in TEXT_KEYS},
    )


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise BookError(f"{path}: {error}") from error


def write_bytes(path: Path, data: bytes) -> None:
    """Write whole or not at all, so an interrupted run leaves nothing to be skipped as done."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(data)
    partial.replace(path)


def write_json(path: Path, value: dict) -> None:
    write_bytes(path, (json.dumps(value, ensure_ascii=False, indent=1) + "\n").encode())
