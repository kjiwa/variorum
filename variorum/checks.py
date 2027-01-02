"""check: what in the book still needs a person."""

from variorum.archive import page_link
from variorum.book import Book, BookError, read_json, succeeded
from variorum.collate import FIELDS, canonical, compare_key

# Gujarati order puts anusvara after the consonants and ignores the under-dot.
ORDER = str.maketrans({"\u0a82": "\u0aba", "\u0abc": None})
MISSING = "missing pages"
COUNTS = "differing entry counts"
UNREADABLE = "leaves a reader cannot read"
NUMBERS = "printed page numbers in doubt"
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
    records = {reader.name: succeeded(book, reader.name, leaf) for reader in book.readers_of(leaf)}
    counts = {name: len(record["entries"]) for name, record in records.items() if record}
    if len(set(counts.values())) < 2:
        return []
    return [(COUNTS, leaf, ": " + ", ".join(f"{name} {n}" for name, n in counts.items()))]


def _unreadable_failures(book: Book) -> list[tuple[str, int, str]]:
    return [
        (UNREADABLE, leaf, f": {reader.name}")
        for reader in book.readers
        for leaf in reader.unreadable
    ]


def _offset(leaf: int, printed: object) -> int | None:
    """How far the printed number runs ahead of the leaf, or None when it is not a number."""
    try:
        return int(compare_key(str(printed))) - leaf
    except ValueError:
        return None


def _neighbours(index: int, count: int) -> tuple[int, int]:
    """The numbered leaves on either side; at an end of the book, the two on the one side."""
    if index == 0:
        return 1, 2
    if index == count - 1:
        return index - 2, index - 1
    return index - 1, index + 1


def _number_failures(book: Book) -> list[tuple[str, int, str]]:
    leaves = [leaf for leaf in book.leaves if book.page(leaf).exists()]
    printed = {leaf: read_json(book.page(leaf)).get("printed_page") for leaf in leaves}
    failures = [(NUMBERS, leaf, ": none agreed") for leaf in leaves if printed[leaf] is None]
    numbered = [
        (leaf, offset) for leaf in leaves if (offset := _offset(leaf, printed[leaf])) is not None
    ]
    # Two numbers that differ do not say which of them is wrong.
    if len(numbered) < 3:
        return failures
    for index, (leaf, offset) in enumerate(numbered):
        near = [numbered[other][1] for other in _neighbours(index, len(numbered))]
        # A lasting change of numbering shares its offset with a neighbour; a misread does not.
        if offset not in near:
            failures.append((NUMBERS, leaf, f": {printed[leaf]}"))
    return failures


def check(book: Book) -> int:
    failures = [
        failure
        for leaf in book.leaves
        for failure in _page_failures(book, leaf) + _count_failures(book, leaf)
    ]
    failures += _unreadable_failures(book) + _number_failures(book)
    kinds = (MISSING, COUNTS, UNREADABLE, NUMBERS, MARKS, INVERSIONS, DISPUTED)
    for kind in kinds:
        print(f"{kind}: {sum(found == kind for found, _, _ in failures)}")
    for kind, leaf, detail in sorted(failures, key=lambda f: (kinds.index(f[0]), f[1])):
        where = page_link(book, leaf) or book.image(leaf)
        print(f"\n{kind}: leaf {leaf}{detail}\n  {where}", end="")
    if failures:
        print()
    return 1 if failures else 0
