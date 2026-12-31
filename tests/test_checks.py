import unittest
from pathlib import Path

from tests.support import BOOK, copy_book, drop_identifier, quietly
from variorum import book
from variorum.book import read_json, write_json
from variorum.checks import check, known_mark, order_key

DISPUTED = Path(__file__).parent / "book-disputed"


class Check(unittest.TestCase):
    def setUp(self):
        self.book = book.load(copy_book(self))

    def edit(self, path, change):
        value = read_json(path)
        change(value["entries"])
        write_json(path, value)

    def assert_fails(self, count: str):
        status, out = quietly(check, self.book)
        self.assertEqual(status, 1)
        self.assertIn(count, out)
        self.assertIn("https://archive.org/details/synthetic-book/page/n1", out)

    def test_the_clean_book_passes(self):
        status, out = quietly(check, book.load(BOOK))
        self.assertEqual((status, out.count(": 0")), (0, 5))

    def test_the_disputed_copy_fails(self):
        status, out = quietly(check, book.load(DISPUTED))
        self.assertEqual(status, 1)
        self.assertIn("disputed entries: 1", out)

    def test_missing_page(self):
        self.book.page(1).unlink()
        self.assert_fails("missing pages: 1")

    def test_a_case_without_an_identifier_names_the_image(self):
        drop_identifier(self.book.root)
        self.book = book.load(self.book.root)
        self.book.page(1).unlink()
        status, out = quietly(check, self.book)
        self.assertEqual(status, 1)
        self.assertIn(f"missing pages: leaf 1\n  {self.book.image(1)}\n", out)
        self.assertNotIn("archive.org", out)

    def test_differing_entry_counts(self):
        self.edit(self.book.reading("second", 1), lambda entries: entries.pop())
        self.assert_fails("differing entry counts: 1")

    def test_part_of_speech_outside_the_set(self):
        self.edit(self.book.page(1), lambda entries: entries[0].update(pos="adv."))
        self.assert_fails("part-of-speech marks outside the set: 1")

    def test_order_inversion(self):
        self.edit(self.book.page(1), lambda entries: entries[0].update(headword="zed"))
        self.assert_fails("order inversions: 1")

    def test_a_malformed_edit_is_named(self):
        for change in ({"status": "settled"}, {"gloss": None}):
            self.setUp()
            self.edit(self.book.page(1), lambda entries, c=change: entries[0].update(c))
            with self.assertRaisesRegex(book.BookError, "entry 1"):
                quietly(check, self.book)


class Marks(unittest.TestCase):
    PARTS = ("n.", "v.", "n. pl.")

    def test_whole_or_run_of_known_abbreviations(self):
        for mark in ("n.", "n", "n. pl.", "n.pl.", "n. v.", ""):
            self.assertTrue(known_mark(mark, self.PARTS), mark)
        for mark in ("pl.", "adv.", "n. adv."):
            self.assertFalse(known_mark(mark, self.PARTS), mark)


class Order(unittest.TestCase):
    def test_key(self):
        self.assertLess(order_key("ખહ"), order_key("ખ\u0a82"))
        self.assertEqual(order_key("ખ\u0abc"), order_key("ખ"))
        self.assertEqual(order_key("Dovu: dovi"), "dovu")
