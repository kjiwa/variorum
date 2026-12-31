"""fetch: one page image per body leaf from archive.org."""

import http.client
import urllib.request
from urllib.parse import quote

from variorum.book import Book, BookError, write_bytes

URL = "https://archive.org/download/{}/page/n{}.jpg"


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "variorum"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    if not data.startswith(b"\xff\xd8"):
        raise ValueError("the response is not a JPEG image")
    return data


def fetch(book: Book) -> int:
    if book.identifier is None:
        raise BookError(
            f"{book.root}: book.toml has no identifier to download from; "
            "put the page images in images/ as n0000.jpg files"
        )
    failed = 0
    for leaf in book.leaves:
        target = book.image(leaf)
        if target.exists():
            print(f"leaf {leaf}: skipped, image exists")
            continue
        try:
            write_bytes(target, _download(URL.format(quote(book.identifier), leaf)))
        except (OSError, ValueError, http.client.HTTPException) as error:
            failed += 1
            print(f"leaf {leaf}: failed: {error}")
            continue
        print(f"leaf {leaf}: fetched")
    return 1 if failed else 0
