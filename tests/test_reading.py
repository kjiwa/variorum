import unittest

from tests.support import copy_book, page, quietly, stub
from variorum import book
from variorum.book import read_json
from variorum.reading import build_prompt, read, succeeded

NAMES = ("first", "second", "third")


class Read(unittest.TestCase):
    def setUp(self):
        self.book = book.load(copy_book(self, without=("readings", "pages")))

    def records(self):
        return [read_json(self.book.reading(name, 1)) for name in NAMES]

    def test_records_entries_tokens_and_cost(self):
        calls = []
        status, _ = quietly(read, self.book, stub(page(), calls=calls))
        self.assertEqual((status, len(calls)), (0, 3))
        for record in self.records():
            self.assertEqual(len(record["entries"]), 6)
            self.assertEqual((record["input_tokens"], record["output_tokens"]), (100, 50))
            self.assertEqual(record["cost_usd"], 0.01)
        content = calls[0][0].parts[-1].content
        self.assertEqual(content[0], build_prompt(self.book))
        self.assertEqual(content[1].data, self.book.image(1).read_bytes())

    def test_skips_what_was_read(self):
        quietly(read, self.book, stub(page()))
        calls = []
        status, out = quietly(read, self.book, stub(page(), calls=calls))
        self.assertEqual((status, calls, out.count("skipped")), (0, [], 3))

    def test_a_cut_off_or_unparsed_response_is_a_failure_and_is_retried(self):
        for text, finish_reason in ((page()[:40], "length"), (page(), "length"), ("no", "stop")):
            with self.subTest(text=text[:8], finish_reason=finish_reason):
                self.setUp()
                status, _ = quietly(read, self.book, stub(text, finish_reason))
                self.assertEqual(status, 1)
                for record in self.records():
                    self.assertIn("error", record)
                    self.assertNotIn("entries", record)
                    self.assertEqual(record["cost_usd"], 0.01)
                self.assertIsNone(succeeded(self.book, "first", 1))
                status, _ = quietly(read, self.book, stub(page()))
                self.assertEqual(status, 0)
                for record in self.records():
                    self.assertNotIn("error", record)
                    self.assertEqual(record["cost_usd"], 0.02)

    def test_a_missing_image_is_a_failure(self):
        self.book.image(1).unlink()
        status, out = quietly(read, self.book, stub(page()))
        self.assertEqual(status, 1)
        self.assertIn("run fetch first", out)

    def test_the_prompt_takes_the_book_from_its_settings(self):
        prompt = build_prompt(self.book)
        for text in (
            "Exemplish-Sample dictionary",
            "Latin script",
            "n., v., adj.",
            self.book.notes,
        ):
            self.assertIn(text, prompt)
        self.assertNotIn("Gujarati", prompt)
