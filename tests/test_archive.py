import http.client
import io
import unittest
from unittest import mock

from tests.support import copy_book, drop_identifier, quietly
from variorum import book
from variorum.archive import fetch

JPEG = b"\xff\xd8 image"


class Fetch(unittest.TestCase):
    def setUp(self):
        self.root = copy_book(self, without=("images",))
        self.book = book.load(self.root)

    def fetch(self, body: bytes):
        with mock.patch(
            "urllib.request.urlopen", side_effect=lambda *a, **k: io.BytesIO(body)
        ) as u:
            status, out = quietly(fetch, self.book)
        return status, out, u

    def test_downloads_each_leaf_then_skips_it(self):
        status, _, urlopen = self.fetch(JPEG)
        self.assertEqual((status, self.book.image(1).read_bytes()), (0, JPEG))
        self.assertEqual(
            urlopen.call_args.args[0].full_url,
            "https://archive.org/download/synthetic-book/page/n1.jpg",
        )
        status, out, urlopen = self.fetch(JPEG)
        self.assertEqual((status, urlopen.call_count), (0, 0))
        self.assertIn("skipped", out)

    def test_a_cut_off_download_fails_that_leaf_and_goes_on(self):
        path = self.root / "book.toml"
        path.write_text(path.read_text().replace("[1, 1]", "[1, 2]"))
        self.book = book.load(self.root)
        cut = http.client.IncompleteRead(b"")
        with mock.patch("urllib.request.urlopen", side_effect=[cut, io.BytesIO(JPEG)]):
            status, _ = quietly(fetch, self.book)
        self.assertEqual(status, 1)
        self.assertEqual([self.book.image(n).exists() for n in (1, 2)], [False, True])

    def test_a_book_without_an_identifier_has_nothing_to_download(self):
        drop_identifier(self.root)
        self.book = book.load(self.root)
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaisesRegex(book.BookError, r"images/ as n0000\.jpg"):
                quietly(fetch, self.book)
        urlopen.assert_not_called()

    def test_something_other_than_an_image_is_not_kept(self):
        status, _, _ = self.fetch(b"<html>")
        self.assertEqual(status, 1)
        self.assertFalse(self.book.image(1).exists())
