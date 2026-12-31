"""check: what in the book still needs a person."""

from variorum.book import Book, BookError, read_json
from variorum.collate import FIELDS, canonical
from variorum.reading import succeeded

# Gujarati order puts anusvara after the consonants and ignores the under-dot.
ORDER = str.maketrans({"\u0a82": "\u0aba", "\u0abc": None})
MISSING = "missing pages"
COUNTS = "differing entry counts"
MARKS = "part-of-speech marks outside the set"
INVERSIONS = "order inversions"
DISPUTED = "disputed entries"


def order_key(headword: str) -> str:
    return canonical(headword).split(":")[0].translate(ORDER).casefold()


def _mark(pos: str) -> tuple[str, ...]:
    return tuple(part for piece in canonical(pos).split(".") if (part := piece.strip(" ,")))


def known_mark(pos: str, parts_of_speech: tuple[str, ...]) -> bool:
    """Whether the mark is in the set, whole or as a run of abbreviations that each are."""
    allowed = {_mark(part) for part in parts_of_speech}
    mark = _mark(pos)
    return mark in allowed or all((part,) in allowed for part in mark)


def _entries(book: Book, leaf: int) -> list[dict]:
    path = book.page(leaf)
    entries = read_json(path).get("entries")
    if not isinstance(entries, list):
        raise BookError(f"{path}: no list of entries")
    for number, entry in enumerate(entries, 1):
        status = entry.get("status")
        if status not in ("agreed", "disputed"):
            raise BookError(f"{path}: entry {number}: status must be agreed or disputed")
        if status == "agreed" and not all(isinstance(entry.get(f), str) for f in FIELDS):
            raise BookError(f"{path}: entry {number}: agreed, so it needs {', '.join(FIELDS)}")
    return entries


def _page_failures(book: Book, leaf: int) -> list[tuple[str, int, str]]:
    if not book.page(leaf).exists():
        return [(MISSING, leaf, "")]
    failures, previous = [], None
    for number, entry in enumerate(_entries(book, leaf), 1):
        where = f", entry {number}"
        if entry["status"] == "disputed":
            failures.append((DISPUTED, leaf, where))
            continue
        if not known_mark(entry["pos"], book.parts_of_speech):
            failures.append((MARKS, leaf, f"{where}: {entry['pos']}"))
        key = order_key(entry["headword"])
        if previous is not None and key < previous:
            failures.append((INVERSIONS, leaf, f"{where}: {entry['headword']}"))
        previous = key
    return failures


def _count_failures(book: Book, leaf: int) -> list[tuple[str, int, str]]:
    records = {reader.name: succeeded(book, reader.name, leaf) for reader in book.readers}
    counts = {name: len(record["entries"]) for name, record in records.items() if record}
    if len(set(counts.values())) < 2:
        return []
    return [(COUNTS, leaf, ": " + ", ".join(f"{name} {n}" for name, n in counts.items()))]


def check(book: Book) -> int:
    failures = [
        failure
        for leaf in book.leaves
        for failure in _page_failures(book, leaf) + _count_failures(book, leaf)
    ]
    kinds = (MISSING, COUNTS, MARKS, INVERSIONS, DISPUTED)
    for kind in kinds:
        print(f"{kind}: {sum(found == kind for found, _, _ in failures)}")
    for kind, leaf, detail in sorted(failures, key=lambda f: (kinds.index(f[0]), f[1])):
        print(f"\n{kind}: leaf {leaf}{detail}\n  {book.link(leaf)}", end="")
    if failures:
        print()
    return 1 if failures else 0
