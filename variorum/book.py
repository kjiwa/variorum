"""A book directory: the settings in book.toml and where each file goes."""

import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

PROVIDER = "openrouter:"
LANGUAGE_KEYS = ("headword_language", "gloss_language")
TEXT_KEYS = (*LANGUAGE_KEYS, "notes")
KEYS = {*LANGUAGE_KEYS, "body_leaves", "parts_of_speech", "readers"}
OPTIONAL_KEYS = {"notes", "source"}
READER_KEYS = {"model", "reasoning", "unreadable"}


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
    source: str | None
    headword_language: str
    gloss_language: str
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

    def readers_of(self, leaf: int) -> tuple[Reader, ...]:
        """The readers that do not list the leaf as unreadable."""
        return tuple(reader for reader in self.readers if leaf not in reader.unreadable)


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
    unknown = ", ".join(sorted(table.keys() - READER_KEYS))
    _require(not unknown, f"reader {name}: unknown keys {unknown}")
    model = table.get("model", "")
    _require(
        isinstance(model, str) and re.fullmatch(rf"{PROVIDER}[^/]+/.+", model) is not None,
        f"reader {name}: model must be {PROVIDER}<vendor>/<model>, not {model!r}",
    )
    reasoning = table.get("reasoning")
    _require(
        reasoning is None or isinstance(reasoning, str),
        f"reader {name}: reasoning must be a string, not {reasoning!r}",
    )
    unreadable = table.get("unreadable", [])
    _require(
        isinstance(unreadable, list) and all(type(leaf) is int for leaf in unreadable),
        f"reader {name}: unreadable must be a list of leaves, not {unreadable!r}",
    )
    return Reader(name, model, reasoning, tuple(dict.fromkeys(unreadable)))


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


def _is_filled(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _strings(key: str, value: object) -> tuple[str, ...]:
    _require(
        isinstance(value, list) and value and all(_is_filled(item) for item in value),
        f"{key} must be a list of one or more strings, none blank, not {value!r}",
    )
    return tuple(value)


def _is_web_address(value: object) -> bool:
    if not isinstance(value, str) or any(char.isspace() for char in value):
        return False
    parts = urlsplit(value)
    return parts.scheme in ("http", "https") and parts.hostname is not None


def _source(value: object) -> str | None:
    _require(
        value is None or _is_web_address(value),
        f"source must be an http or https address, or left out, not {value!r}",
    )
    return value


def _book(root: Path, settings: dict) -> Book:
    missing = ", ".join(sorted(KEYS - settings.keys()))
    _require(not missing, f"missing {missing}")
    unknown = ", ".join(sorted(settings.keys() - KEYS - OPTIONAL_KEYS))
    _require(not unknown, f"unknown keys {unknown}")
    settings = {"notes": "", **settings}
    for key in TEXT_KEYS:
        _require(isinstance(settings[key], str), f"{key} must be a string, not {settings[key]!r}")
    for key in LANGUAGE_KEYS:
        _require(_is_filled(settings[key]), f"{key} must not be blank")
    found = Book(
        root=root,
        source=_source(settings.get("source")),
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


def succeeded(book: Book, reader: str, leaf: int) -> dict | None:
    """The reading, unless there is none or it records a failure."""
    path = book.reading(reader, leaf)
    if not path.exists():
        return None
    record = read_json(path)
    return None if "error" in record else record


def refuse_stale(book: Book) -> None:
    """Stop before a reading made with other settings is counted under these."""
    for leaf in book.leaves:
        for reader in book.readers:
            record = succeeded(book, reader.name, leaf)
            if record is None:
                continue
            for key, now in (("model", reader.model), ("reasoning", reader.reasoning)):
                if record.get(key) != now:
                    raise BookError(
                        f"{book.reading(reader.name, leaf)}: read with {key} {record.get(key)!r}, "
                        f"book.toml has {now!r}; set it back, or delete the file to read it again"
                    )


def is_jpeg(data: bytes) -> bool:
    return data.startswith(b"\xff\xd8")


def write_bytes(path: Path, data: bytes) -> None:
    """Write whole or not at all, so an interrupted run leaves nothing to be skipped as done."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(data)
    partial.replace(path)


def write_json(path: Path, value: dict) -> None:
    write_bytes(path, (json.dumps(value, ensure_ascii=False, indent=1) + "\n").encode())
