import unittest

from tests.support import (
    BOOK,
    ENTRIES,
    assert_refuses_stale_readings,
    copy_book,
    entry,
    mark_unreadable,
    page,
    quietly,
    stub,
)
from variorum import book
from variorum.book import read_json, write_json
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

    def test_a_reading_needs_a_reader_who_is_certain_of_it(self):
        unsure = (*self.A, True)
        cases = (
            ((unsure, unsure, self.B), "disputed"),
            ((unsure, unsure, unsure), "disputed"),
            ((unsure, self.A, self.B), "agreed"),
            ((self.A, unsure, unsure), "agreed"),
        )
        for readings, status in cases:
            with self.subTest(readings=readings):
                found = judge(column(*readings), VENDORS)
                self.assertEqual(found["status"], status)
                self.assertEqual("gloss" in found, status == "agreed")

    def test_the_stored_text_is_as_read_in_nfc(self):
        word = ("\u0a96'\u0a9f", "n.", "cafe\u0301 \u0a96\u0ac7\u0abe")
        found = judge(column(word, word, word), VENDORS)
        self.assertEqual(found["headword"], "\u0a96'\u0a9f")
        self.assertEqual(found["gloss"], "caf\u00e9 \u0a96\u0ac7\u0abe")


class Align(unittest.TestCase):
    def test_a_dropped_entry_does_not_shift_the_rest(self):
        full = [entry(*e) for e in ENTRIES]
        columns = align({"first": full, "second": full[:2] + full[3:]})
        self.assertEqual(len(columns), 6)
        self.assertEqual([c.get("second") is None for c in columns].index(True), 2)
        self.assertEqual(columns[3]["second"], columns[3]["first"])

    def test_a_reader_with_no_match_for_many_entries(self):
        full = [entry(w, "n.", "x") for w in "ab cd ef gh ij kl mn op qr".split()]
        for other in ([], full[7:], full[:2]):
            with self.subTest(matched=len(other)):
                columns = align({"first": full, "second": other})
                self.assertEqual([c["first"] for c in columns], full)
                self.assertEqual([c["second"] for c in columns if "second" in c], other)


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

    def test_proceeds_without_a_reader_that_cannot_read_the_leaf(self):
        for leftover in (False, True):
            with self.subTest(leftover=leftover):
                root = copy_book(self, without=("pages",))
                mark_unreadable(root, "beta/small")
                self.book = book.load(root)
                if not leftover:
                    self.book.reading("third", 1).unlink()
                status, _ = quietly(merge, self.book)
                self.assertEqual(status, 0)
                found = read_json(self.book.page(1))
                self.assertEqual(found["printed_page"], "1")
                self.assertEqual(
                    found["printed_pages"], {"first": "1", "second": "1", "third": None}
                )
                for merged in found["entries"]:
                    self.assertEqual(merged["status"], "agreed")
                    self.assertEqual(list(merged["variants"]), list(VENDORS))
                    self.assertIsNone(merged["variants"]["third"])

    def test_waits_when_the_readers_left_are_of_one_vendor(self):
        mark_unreadable(self.book.root, "alpha/large")
        self.book = book.load(self.book.root)
        status, out = quietly(merge, self.book)
        self.assertEqual(status, 1)
        self.assertIn(
            "leaf 1: not merged, the readers that can read it are not of two vendors\n", out
        )
        self.assertFalse(self.book.page(1).exists())

    def test_the_page_carries_each_readers_variant(self):
        quietly(merge, self.book)
        first = read_json(self.book.page(1))["entries"][0]
        self.assertEqual(sorted(first["variants"]), ["first", "second", "third"])

    def test_the_printed_page_needs_two_vendors(self):
        cases = ((("5", "5", "6"), "5"), (("5", "6", "6"), None), (("", "", ""), ""))
        for values, expected in cases:
            with self.subTest(values=values):
                self.book = book.load(copy_book(self, without=("pages",)))
                for name, value in zip(VENDORS, values, strict=True):
                    path = self.book.reading(name, 1)
                    write_json(path, read_json(path) | {"printed_page": value})
                quietly(merge, self.book)
                found = read_json(self.book.page(1))
                self.assertEqual(found["printed_page"], expected)
                self.assertEqual(found["printed_pages"], dict(zip(VENDORS, values, strict=True)))

    def test_a_reading_by_other_settings_is_refused(self):
        assert_refuses_stale_readings(self, merge)
