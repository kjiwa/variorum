"""fetch: one page image per body leaf from archive.org."""

import http.client
import urllib.request
from urllib.parse import quote, urlsplit

from variorum.book import Book, BookError, is_jpeg, write_bytes

HOSTS = ("archive.org", "www.archive.org")
URL = "https://archive.org/download/{}/page/n{}.jpg"


def _item(source: str | None) -> str | None:
    """The archive.org item a source names, or None when it names none."""
    if source is None:
        return None
    parts = urlsplit(source)
    # A copied link often goes on past the item, to a page and a view.
    segments = [*parts.path.split("/"), "", ""]
    if parts.hostname not in HOSTS or segments[1] != "details":
        return None
    return segments[2] or None


def page_link(book: Book, leaf: int) -> str | None:
    item = _item(book.source)
    if item is None:
        return None
    return f"https://archive.org/details/{item}/page/n{leaf}"


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "variorum"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    if not is_jpeg(data):
        raise ValueError("the response is not a JPEG image")
    return data


def fetch(book: Book) -> int:
    item = _item(book.source)
    if item is None:
        found = (
            "there is no source"
            if book.source is None
            else f"source {book.source!r} is not an archive.org item"
        )
        raise BookError(
            f"{book.root / 'book.toml'}: {found} to download from; "
            "put the page images in images/ as n0000.jpg files"
        )
    failed = 0
    for leaf in book.leaves:
        target = book.image(leaf)
        if target.exists():
            print(f"leaf {leaf}: skipped, image exists")
            continue
        try:
            write_bytes(target, _download(URL.format(quote(item), leaf)))
        except (OSError, ValueError, http.client.HTTPException) as error:
            failed += 1
            print(f"leaf {leaf}: failed: {error}")
            continue
        print(f"leaf {leaf}: fetched")
    return 1 if failed else 0
