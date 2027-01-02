import http.client
import io
import unittest
from unittest import mock

from tests.support import SOURCE, copy_book, drop_source, edit_settings, quietly
from variorum import book
from variorum.archive import fetch, page_link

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

    def test_a_book_without_a_source_has_nothing_to_download(self):
        drop_source(self.root)
        self.assert_nothing_to_download(r"no source .*images/ as n0000\.jpg")

    def test_a_source_on_another_site_is_named_and_not_downloaded_from(self):
        sources = (
            "https://example.org/details/synthetic-book",
            "https://archive.org/download/synthetic-book",
            "https://archive.org/details/",
            "https://archive.org",
        )
        previous = SOURCE
        for source in sources:
            with self.subTest(source=source):
                edit_settings(self.root, f'"{previous}"', f'"{source}"')
                previous = source
                self.assert_nothing_to_download(rf"'{source}'.*images/ as n0000\.jpg")
                self.assertIsNone(page_link(self.book, 1))

    def assert_nothing_to_download(self, message: str):
        self.book = book.load(self.root)
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaisesRegex(book.BookError, message):
                quietly(fetch, self.book)
        urlopen.assert_not_called()

    def test_the_item_is_read_from_any_form_of_its_address(self):
        sources = (
            SOURCE,
            f"{SOURCE}/",
            f"{SOURCE}/page/n5/mode/2up",
            "http://archive.org/details/synthetic-book",
            "https://www.archive.org/details/synthetic-book?view=theater",
        )
        previous = SOURCE
        for source in sources:
            with self.subTest(source=source):
                edit_settings(self.root, f'"{previous}"', f'"{source}"')
                previous = source
                self.assertEqual(page_link(book.load(self.root), 1), f"{SOURCE}/page/n1")

    def test_a_page_of_a_book_without_a_source_has_no_link(self):
        drop_source(self.root)
        self.assertIsNone(page_link(book.load(self.root), 1))

    def test_something_other_than_an_image_is_not_kept(self):
        status, _, _ = self.fetch(b"<html>")
        self.assertEqual(status, 1)
        self.assertFalse(self.book.image(1).exists())
