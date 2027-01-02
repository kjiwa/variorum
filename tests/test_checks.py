import re
import unittest
from pathlib import Path

from tests.support import (
    BOOK,
    copy_book,
    drop_archive_org,
    edit_settings,
    mark_unreadable,
    quietly,
)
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
        self.assertEqual((status, out.count(": 0")), (0, 7))

    def test_the_disputed_copy_fails(self):
        status, out = quietly(check, book.load(DISPUTED))
        self.assertEqual(status, 1)
        self.assertIn("disputed entries: 1", out)

    def test_missing_page(self):
        self.book.page(1).unlink()
        self.assert_fails("missing pages: 1")

    def test_a_case_without_an_archive_org_item_names_the_image(self):
        drop_archive_org(self.book.root)
        self.book = book.load(self.book.root)
        self.book.page(1).unlink()
        status, out = quietly(check, self.book)
        self.assertEqual(status, 1)
        self.assertIn(f"missing pages: leaf 1\n  {self.book.image(1)}\n", out)
        self.assertNotIn("archive.org", out)

    def test_differing_entry_counts(self):
        self.edit(self.book.reading("second", 1), lambda entries: entries.pop())
        self.assert_fails("differing entry counts: 1")

    def test_a_leaf_a_reader_cannot_read_is_counted_and_its_reading_left_out(self):
        mark_unreadable(self.book.root, "beta/small")
        self.book = book.load(self.book.root)
        self.edit(self.book.reading("third", 1), lambda entries: entries.pop())
        self.assert_fails("leaves a reader cannot read: 1")
        _, out = quietly(check, self.book)
        self.assertIn("leaves a reader cannot read: leaf 1: third\n", out)
        self.assertIn("differing entry counts: 0", out)

    def test_a_leaf_listed_twice_counts_once(self):
        mark_unreadable(self.book.root, "beta/small")
        edit_settings(self.book.root, "unreadable = [1]", "unreadable = [1, 1]")
        self.book = book.load(self.book.root)
        self.assert_fails("leaves a reader cannot read: 1")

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


class PageNumbers(unittest.TestCase):
    def numbered(self, *printed):
        """The book widened to one leaf per value, each page a copy of the first."""
        root = copy_book(self)
        edit_settings(root, "body_leaves = [1, 1]", f"body_leaves = [1, {len(printed)}]")
        wide = book.load(root)
        first = read_json(wide.page(1))
        for leaf, value in enumerate(printed, 1):
            write_json(wide.page(leaf), first | {"leaf": leaf, "printed_page": value})
        return wide

    def doubted(self, *printed):
        _, out = quietly(check, self.numbered(*printed))
        listed = re.findall(r"^printed page numbers in doubt: leaf (\d+)", out, re.M)
        return [int(leaf) for leaf in listed]

    def test_numbers_in_sequence_pass(self):
        status, out = quietly(check, self.numbered("5", "6", "7", "8"))
        self.assertEqual(status, 0)
        self.assertIn("printed page numbers in doubt: 0", out)

    def test_one_misread_is_listed_once(self):
        cases = (
            (("5", "6", "17", "8", "9"), [3]),
            (("15", "6", "7", "8"), [1]),
            (("5", "16", "7", "8"), [2]),
            (("5", "6", "17", "8"), [3]),
            (("5", "6", "7", "18"), [4]),
        )
        for printed, leaves in cases:
            with self.subTest(printed=printed):
                self.assertEqual(self.doubted(*printed), leaves)

    def test_a_misread_is_printed_as_read(self):
        status, out = quietly(check, self.numbered("૩", "૪", "૧૫", "૬", "૭"))
        self.assertEqual(status, 1)
        self.assertIn("printed page numbers in doubt: 1", out)
        self.assertIn("printed page numbers in doubt: leaf 3: ૧૫\n", out)

    def test_a_lasting_change_of_numbering_passes(self):
        self.assertEqual(self.doubted("5", "6", "7", "18", "19", "20"), [])

    def test_a_number_no_two_vendors_gave_is_listed(self):
        status, out = quietly(check, self.numbered("5", None, "7"))
        self.assertEqual(status, 1)
        self.assertIn("printed page numbers in doubt: leaf 2: none agreed\n", out)

    def test_punctuation_around_a_number_is_not_part_of_it(self):
        self.assertEqual(self.doubted("(5)", "6", "- 7 -", "8."), [])
        self.assertEqual(self.doubted("(5)", "(16)", "(7)", "(8)"), [2])

    def test_two_numbers_alone_are_not_compared(self):
        self.assertEqual(self.doubted("5", "16"), [])
        self.assertEqual(self.doubted("5", "", "16"), [])

    def test_a_page_with_no_number_or_none_in_digits_is_passed_over(self):
        self.assertEqual(self.doubted("5", "", "7", "xii", "9"), [])
        self.assertEqual(self.doubted("5", "", "17", "xii", "9", "10"), [3])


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
