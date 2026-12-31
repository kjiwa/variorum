import io
import unittest
from unittest import mock

from tests.support import copy_book, quietly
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

    def test_something_other_than_an_image_is_not_kept(self):
        status, _, _ = self.fetch(b"<html>")
        self.assertEqual(status, 1)
        self.assertFalse(self.book.image(1).exists())
