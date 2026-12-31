import unittest

from tests.support import BOOK, ENTRIES, copy_book, entry, page, quietly, stub
from variorum import book
from variorum.book import read_json
from variorum.collate import align, canonical, compare_key, judge, merge
from variorum.reading import read

VENDORS = {"first": "alpha", "second": "beta", "third": "beta"}


def column(first, second, third):
    readings = zip(VENDORS, (first, second, third), strict=True)
    return {reader: entry(*reading) for reader, reading in readings if reading}


class Sameness(unittest.TestCase):
    def test_spacing_punctuation_and_joiners_do_not_count(self):
        self.assertEqual(compare_key("to fold, twice."), compare_key("to  fold twice"))
        self.assertEqual(compare_key("ખટ\u200cમ"), compare_key("ખટમ"))
        self.assertNotEqual(compare_key("to fold twice"), compare_key("to fold thrice"))

    def test_gujarati_encodings_that_print_alike_are_one(self):
        self.assertEqual(canonical("ખ\u0ac7\u0abe"), "ખો")
        for apostrophe in "'\u2018\u2019\u02bc":
            self.assertEqual(canonical(f"ખ{apostrophe}ટ"), "ખંટ")
        self.assertEqual(canonical("ખટ 'મત'"), "ખટ 'મત'")

    def test_other_scripts_are_left_as_read(self):
        for text in ("don't", "l\u2019eau", "o\u02bcahu", "'quoted'", "\u0926\u093f\u0928"):
            self.assertEqual(canonical(text), text)


class Judge(unittest.TestCase):
    A = ("crait", "v.", "to fold twice")
    B = ("crait", "v.", "to fold thrice")

    def test_two_vendors_alike_agree(self):
        for readings in ((self.A, self.A, self.B), (self.A, self.B, self.A)):
            found = judge(column(*readings), VENDORS)
            self.assertEqual((found["status"], found["gloss"]), ("agreed", "to fold twice"))
            self.assertEqual(list(found["variants"]), list(VENDORS))

    def test_one_vendor_alike_does_not(self):
        found = judge(column(self.A, self.B, self.B), VENDORS)
        self.assertEqual(found["status"], "disputed")
        self.assertNotIn("gloss", found)

    def test_a_missing_reading_is_recorded(self):
        found = judge(column(self.A, None, self.B), VENDORS)
        self.assertEqual((found["status"], found["variants"]["second"]), ("disputed", None))

    def test_punctuation_alone_keeps_the_first_readers_text(self):
        dotted = ("crait", "v", "to fold, twice")
        found = judge(column(dotted, self.A, None), VENDORS)
        self.assertEqual((found["status"], found["gloss"]), ("agreed", "to fold, twice"))

    def test_two_readings_each_from_two_vendors_is_a_dispute(self):
        vendors = VENDORS | {"fourth": "alpha"}
        entries = column(self.A, self.A, self.B) | {"fourth": entry(*self.B)}
        self.assertEqual(judge(entries, vendors)["status"], "disputed")


class Align(unittest.TestCase):
    def test_a_dropped_entry_does_not_shift_the_rest(self):
        full = [entry(*e) for e in ENTRIES]
        columns = align({"first": full, "second": full[:2] + full[3:]})
        self.assertEqual(len(columns), 6)
        self.assertEqual([c.get("second") is None for c in columns].index(True), 2)
        self.assertEqual(columns[3]["second"], columns[3]["first"])


class Merge(unittest.TestCase):
    def setUp(self):
        self.book = book.load(copy_book(self, without=("pages",)))

    def test_reproduces_the_committed_page(self):
        status, _ = quietly(merge, self.book)
        self.assertEqual(status, 0)
        self.assertEqual(self.book.page(1).read_text(), book.load(BOOK).page(1).read_text())

    def test_never_overwrites_a_page(self):
        quietly(merge, self.book)
        self.book.page(1).write_text("edited by hand")
        status, out = quietly(merge, self.book)
        self.assertEqual((status, self.book.page(1).read_text()), (0, "edited by hand"))
        self.assertIn("skipped", out)

    def test_waits_for_every_reader(self):
        self.book = book.load(copy_book(self, without=("pages", "readings")))
        quietly(read, self.book, stub(page()))
        self.book.reading("third", 1).unlink()
        status, out = quietly(merge, self.book)
        self.assertEqual(status, 1)
        self.assertIn("no reading from third", out)
        self.assertFalse(self.book.page(1).exists())

    def test_the_page_carries_each_readers_variant(self):
        quietly(merge, self.book)
        first = read_json(self.book.page(1))["entries"][0]
        self.assertEqual(sorted(first["variants"]), ["first", "second", "third"])
