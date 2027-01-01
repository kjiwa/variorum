"""A book directory: the settings in book.toml and where each file goes."""

import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import get_args, get_type_hints

from pydantic_ai.models.openrouter import OpenRouterReasoning

PROVIDER = "openrouter:"
TEXT_KEYS = ("headword_language", "gloss_language", "script", "notes")
KEYS = {*TEXT_KEYS, "body_leaves", "parts_of_speech", "readers"}
OPTIONAL_KEYS = {"identifier", "columns"}
EFFORTS = get_args(get_type_hints(OpenRouterReasoning)["effort"])


class BookError(Exception):
    """A book directory that cannot be used as it stands."""


@dataclass(frozen=True)
class Reader:
    name: str
    model: str
    reasoning: str | None
    unreadable: tuple[int, ...]

    @property
    def vendor(self) -> str:
        return self.model.removeprefix(PROVIDER).split("/")[0]


@dataclass(frozen=True)
class Book:
    root: Path
    identifier: str | None
    headword_language: str
    gloss_language: str
    script: str
    notes: str
    leaves: range
    parts_of_speech: tuple[str, ...]
    readers: tuple[Reader, ...]
    columns: int

    def image(self, leaf: int) -> Path:
        return self.root / "images" / f"n{leaf:04d}.jpg"

    def reading(self, reader: str, leaf: int) -> Path:
        return self.root / "readings" / reader / f"n{leaf:04d}.json"

    def page(self, leaf: int) -> Path:
        return self.root / "pages" / f"n{leaf:04d}.json"

    def readers_of(self, leaf: int) -> tuple[Reader, ...]:
        """The readers that do not list the leaf as unreadable."""
        return tuple(reader for reader in self.readers if leaf not in reader.unreadable)

    def link(self, leaf: int) -> str:
        if self.identifier is None:
            return str(self.image(leaf))
        return f"https://archive.org/details/{self.identifier}/page/n{leaf}"


def _require(holds: bool, message: str) -> None:
    if not holds:
        raise BookError(message)


def _reader(name: str, table: object) -> Reader:
    # The name is a directory, and some filesystems do not tell cases apart.
    _require(
        re.fullmatch(r"[a-z0-9-]+", name) is not None,
        f"reader {name!r}: a name is lowercase letters, digits and -",
    )
    _require(isinstance(table, dict), f"reader {name}: must be a table, not {table!r}")
    unknown = ", ".join(sorted(table.keys() - {"model", "reasoning", "unreadable"}))
    _require(not unknown, f"reader {name}: unknown keys {unknown}")
    model = table.get("model", "")
    _require(
        isinstance(model, str) and re.fullmatch(rf"{PROVIDER}[^/]+/.+", model) is not None,
        f"reader {name}: model must be {PROVIDER}<vendor>/<model>, not {model!r}",
    )
    reasoning = table.get("reasoning")
    _require(
        reasoning is None or reasoning in EFFORTS,
        f"reader {name}: reasoning must be one of {', '.join(EFFORTS)}, not {reasoning!r}",
    )
    unreadable = table.get("unreadable", [])
    _require(
        isinstance(unreadable, list) and all(type(leaf) is int for leaf in unreadable),
        f"reader {name}: unreadable must be a list of leaves, not {unreadable!r}",
    )
    return Reader(name, model, reasoning, tuple(unreadable))


def _readers(value: object) -> tuple[Reader, ...]:
    _require(isinstance(value, dict), f"readers must be tables, not {value!r}")
    readers = tuple(_reader(name, table) for name, table in value.items())
    _require(
        len({reader.vendor for reader in readers}) > 1,
        "readers must come from at least two vendors to agree on anything",
    )
    return readers


def _leaves(value: object) -> range:
    _require(
        isinstance(value, list)
        and [type(n) for n in value] == [int, int]
        and 0 <= value[0] <= value[1],
        f"body_leaves must be [first, last], not {value!r}",
    )
    return range(value[0], value[1] + 1)


def _require_body_leaves(readers: tuple[Reader, ...], leaves: range) -> None:
    for reader in readers:
        outside = ", ".join(str(leaf) for leaf in reader.unreadable if leaf not in leaves)
        _require(not outside, f"reader {reader.name}: unreadable {outside} outside body_leaves")


def _strings(key: str, value: object) -> tuple[str, ...]:
    _require(
        isinstance(value, list) and all(isinstance(item, str) for item in value),
        f"{key} must be a list of strings, not {value!r}",
    )
    return tuple(value)


def _identifier(value: object) -> str | None:
    _require(
        value is None or (isinstance(value, str) and value.strip() != ""),
        f"identifier must be an archive.org item, or left out, not {value!r}",
    )
    return value


def _columns(value: object) -> int:
    _require(type(value) is int and value in (1, 2), f"columns must be 1 or 2, not {value!r}")
    return value


def _book(root: Path, settings: dict) -> Book:
    missing = ", ".join(sorted(KEYS - settings.keys()))
    _require(not missing, f"missing {missing}")
    unknown = ", ".join(sorted(settings.keys() - KEYS - OPTIONAL_KEYS))
    _require(not unknown, f"unknown keys {unknown}")
    for key in TEXT_KEYS:
        _require(isinstance(settings[key], str), f"{key} must be a string, not {settings[key]!r}")
    found = Book(
        root=root,
        identifier=_identifier(settings.get("identifier")),
        columns=_columns(settings.get("columns", 2)),
        leaves=_leaves(settings["body_leaves"]),
        parts_of_speech=_strings("parts_of_speech", settings["parts_of_speech"]),
        readers=_readers(settings["readers"]),
        **{key: settings[key] for key in TEXT_KEYS},
    )
    _require_body_leaves(found.readers, found.leaves)
    return found


def load(root: Path) -> Book:
    path = root / "book.toml"
    try:
        return _book(root, tomllib.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, BookError) as error:
        # One line, whatever the parser or a value's repr holds.
        raise BookError(f"{path}: {' '.join(str(error).split())}") from error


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
