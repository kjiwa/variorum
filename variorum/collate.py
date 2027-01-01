"""merge: align the readers' entries on each leaf and mark each one agreed or disputed."""

import re
import unicodedata
from collections import Counter
from difflib import SequenceMatcher

from variorum.book import Book, write_json
from variorum.reading import refuse_stale, succeeded

FIELDS = ("headword", "pos", "gloss")
GAP = -0.15

# Each pattern below needs Gujarati code points, so text in another script passes unchanged.
# Two-part vowel signs that print the same as one code point.
VOWELS = {"\u0ac7\u0abe": "\u0acb", "\u0ac8\u0abe": "\u0acc", "\u0ac5\u0abe": "\u0ac9"}
APOSTROPHES = "'\u2018\u2019\u02bc"
QUOTATION = re.compile(rf"(^|[ (,])[{APOSTROPHES}]")
# Anusvara printed as a raised mark after the letter is read as an apostrophe.
RAISED_ANUSVARA = re.compile(rf"(?<=[\u0a80-\u0aff])[{APOSTROPHES}]")


def canonical(text: str) -> str:
    """The text with encodings that print alike made one."""
    text = unicodedata.normalize("NFC", text)
    for pair, sign in VOWELS.items():
        text = text.replace(pair, sign)
    return text if QUOTATION.search(text) else RAISED_ANUSVARA.sub("\u0a82", text)


def _counts(char: str) -> bool:
    """Whether a difference in this character is a difference in the reading."""
    ignored = char.isspace() or char in "\u200c\u200d"
    return not ignored and unicodedata.category(char)[0] not in "PZ"


def compare_key(text: str) -> str:
    """Equal for two readings that differ only in spacing, punctuation or joiners."""
    return "".join(filter(_counts, canonical(text)))


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def _scores(keys: list[str], heads: list[str]) -> tuple[list, list]:
    n, m = len(keys), len(heads)
    likeness = [[_similarity(key, head) - 0.5 for head in heads] for key in keys]
    score = [[(i + j) * GAP if not i or not j else 0.0 for j in range(m + 1)] for i in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            score[i][j] = max(
                score[i - 1][j - 1] + likeness[i - 1][j - 1],
                score[i - 1][j] + GAP,
                score[i][j - 1] + GAP,
            )
    return score, likeness


def _align(columns: list[dict], reader: str, entries: list[dict]) -> list[dict]:
    """Needleman-Wunsch on headwords; an entry with no match opens a column of its own."""
    keys = [
        Counter(compare_key(e["headword"]) for e in column.values()).most_common(1)[0][0]
        for column in columns
    ]
    score, likeness = _scores(keys, [compare_key(e["headword"]) for e in entries])
    merged, i, j = [], len(columns), len(entries)
    # The edges hold products, not sums, so only an inner cell's score is compared.
    while i or j:
        if i and j and score[i][j] == score[i - 1][j - 1] + likeness[i - 1][j - 1]:
            merged.append(columns[i - 1] | {reader: entries[j - 1]})
            i, j = i - 1, j - 1
        elif i and (not j or score[i][j] == score[i - 1][j] + GAP):
            merged.append(columns[i - 1])
            i -= 1
        else:
            merged.append({reader: entries[j - 1]})
            j -= 1
    return merged[::-1]


def align(readings: dict[str, list[dict]]) -> list[dict]:
    """One {reader: entry} per printed entry, in page order."""
    order = sorted(readings, key=lambda reader: -len(readings[reader]))
    columns = [{order[0]: entry} for entry in readings[order[0]]]
    for reader in order[1:]:
        columns = _align(columns, reader, readings[reader])
    return columns


def _backers(keys: dict[str, object], vendors: dict[str, str]) -> list[str]:
    """The readers, in configured order, of the only key that two vendors give; none otherwise."""
    groups: dict[object, list[str]] = {}
    for reader in vendors:
        if reader in keys:
            groups.setdefault(keys[reader], []).append(reader)
    backed = [readers for readers in groups.values() if len({vendors[r] for r in readers}) > 1]
    return backed[0] if len(backed) == 1 else []


def _as_read(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def judge(column: dict, vendors: dict[str, str]) -> dict:
    """The page entry for one column; vendors maps reader to vendor in configured order."""
    variants = {reader: column.get(reader) for reader in vendors}
    keys = {
        reader: tuple(compare_key(entry[field]) for field in FIELDS)
        for reader, entry in column.items()
    }
    backers = _backers(keys, vendors)
    if all(column[reader]["uncertain"] for reader in backers):
        return {"status": "disputed", "variants": variants}
    text = {field: _as_read(column[backers[0]][field]) for field in FIELDS}
    return {"status": "agreed", **text, "variants": variants}


def _printed_page(values: dict[str, str | None], vendors: dict[str, str]) -> str | None:
    keys = {name: compare_key(value) for name, value in values.items() if value is not None}
    backers = _backers(keys, vendors)
    return _as_read(values[backers[0]]) if backers else None


def _merge_leaf(book: Book, leaf: int) -> bool:
    readers = book.readers_of(leaf)
    if len({reader.vendor for reader in readers}) < 2:
        print(f"leaf {leaf}: not merged, the readers that can read it are not of two vendors")
        return False
    records = {reader.name: succeeded(book, reader.name, leaf) for reader in readers}
    if waiting := [name for name, record in records.items() if record is None]:
        print(f"leaf {leaf}: not merged, no reading from {', '.join(waiting)}")
        return False
    vendors = {reader.name: reader.vendor for reader in book.readers}
    columns = align({name: record["entries"] for name, record in records.items()})
    entries = [judge(column, vendors) for column in columns]
    printed = {name: records[name]["printed_page"] if name in records else None for name in vendors}
    page = {
        "leaf": leaf,
        "printed_page": _printed_page(printed, vendors),
        "printed_pages": printed,
        "entries": entries,
    }
    write_json(book.page(leaf), page)
    agreed = sum(entry["status"] == "agreed" for entry in entries)
    print(f"leaf {leaf}: {agreed} agreed, {len(entries) - agreed} disputed")
    return True


def merge(book: Book) -> int:
    refuse_stale(book)
    waiting = 0
    for leaf in book.leaves:
        if book.page(leaf).exists():
            print(f"leaf {leaf}: skipped, page exists")
        elif not _merge_leaf(book, leaf):
            waiting += 1
    return 1 if waiting else 0
