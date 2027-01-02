import functools
import os
import unittest
from unittest import mock

import httpx2
from pydantic_ai import models

from tests.support import (
    BOOK,
    assert_refuses_stale_readings,
    copy_book,
    edit_settings,
    mark_unreadable,
    page,
    quietly,
    stub,
)
from variorum import book
from variorum.book import read_json, succeeded
from variorum.reading import build_prompt, openrouter_model, read

NAMES = ("first", "second", "third")
# pydantic-ai sends a structured request only for a model it knows to take one.
REAL_MODELS = {
    "alpha/large": "anthropic/claude-sonnet-5.6",
    "beta/large": "google/gemini-helium",
    "beta/small": "google/gemini-3.8-flash",
}

TWO_COLUMN_PROMPT = (
    "This is one page of a Exemplish-Sample dictionary printed in Latin script, in two "
    "columns. Read the left column from top to bottom, then the right column.\n\n"
    "Each entry is: a Exemplish headword in bold (it may be several words), then one or "
    "more part-of-speech abbreviations, then a Sample gloss that may wrap onto indented "
    "continuation lines. The book's part-of-speech abbreviations include: n., v., adj.\n\n"
    "Transcribe every entry verbatim in the script it is printed in. Do not translate, "
    "transliterate, normalise spelling or correct apparent errors: a Exemplish headword "
    "need not be a standard Sample word. Join a gloss that wraps over several lines into "
    "one string, and rejoin a word hyphenated across a line break. Ignore the running "
    "header, the page number, watermark text and handwriting, except that printed_page "
    "is the printed page number at the top of the page in the digits as printed, or an "
    "empty string if there is none. If you cannot read a character with confidence, give "
    "your best reading and set uncertain to true for that entry.\n\n"
    "A headword is printed before its part of speech."
)


def filtered(text: str) -> dict:
    """OpenRouter's response when the provider's content filter stops a model part-way."""
    choice = {
        "index": 0,
        "finish_reason": "content_filter",
        "native_finish_reason": "SAFETY",
        "message": {"role": "assistant", "content": text},
        "error": {
            "code": 403,
            "message": "SAFETY",
            "metadata": {"error_type": "content_policy_violation"},
        },
    }
    return {
        "id": "gen-1",
        "object": "chat.completion",
        "created": 1,
        "model": "beta/large",
        "provider": "Beta",
        "choices": [choice],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "cost": 0},
    }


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

    def test_a_leaf_a_reader_cannot_read_is_not_sent(self):
        mark_unreadable(self.book.root, "beta/small")
        self.book = book.load(self.book.root)
        calls = []
        status, out = quietly(read, self.book, stub(page(), calls=calls))
        self.assertEqual((status, len(calls)), (0, 2))
        self.assertIn("leaf 1, third: skipped, unreadable\n", out)
        self.assertFalse(self.book.reading("third", 1).exists())

    def test_an_image_that_is_not_a_jpeg_is_not_sent(self):
        self.book.image(1).write_bytes(b"\x89PNG image")
        calls = []
        status, out = quietly(read, self.book, stub(page(), calls=calls))
        self.assertEqual((status, calls), (1, []))
        self.assertEqual(out.count("not a JPEG"), 3)
        for record in self.records():
            self.assertIn("not a JPEG", record["error"])

    def test_a_reading_by_other_settings_is_refused(self):
        calls = []
        assert_refuses_stale_readings(self, lambda b: read(b, stub(page(), calls=calls)))
        self.assertEqual(calls, [])

    def read_from_openrouter(self, respond):
        """read() through the OpenRouter model, over a transport that answers with respond."""
        client = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
        root = copy_book(self, without=("readings", "pages"))
        toml = root / "book.toml"
        text = toml.read_text()
        for stub_name, real_name in REAL_MODELS.items():
            text = text.replace(stub_name, real_name)
        toml.write_text(text)
        self.book = book.load(root)
        with (
            mock.patch.dict(os.environ, OPENROUTER_API_KEY="k"),
            mock.patch.object(models, "ALLOW_MODEL_REQUESTS", True),
        ):
            make = functools.partial(openrouter_model, http_client=client)
            return quietly(read, self.book, make)

    def test_a_failed_request_is_sent_once(self):
        for status in (429, 500):
            with self.subTest(status=status):
                sent = []

                def respond(request, status=status, sent=sent):
                    sent.append(request)
                    return httpx2.Response(status, json={}, headers={"retry-after": "0"})

                status_code, _ = self.read_from_openrouter(respond)
                self.assertEqual((status_code, len(sent)), (1, 3))

    def test_a_content_filter_stop_is_named_and_is_never_a_reading(self):
        for text in (page()[:60], page()):
            with self.subTest(length=len(text)):
                status, _ = self.read_from_openrouter(
                    lambda request, text=text: httpx2.Response(200, json=filtered(text))
                )
                self.assertEqual(status, 1)
                for record in self.records():
                    self.assertNotIn("entries", record)
                    self.assertIn("SAFETY", record["error"])
                    self.assertNotIn("blen", record["error"])
                    self.assertNotIn("\n", record["error"])

    def test_a_missing_image_is_a_failure(self):
        self.book.image(1).unlink()
        status, out = quietly(read, self.book, stub(page()))
        self.assertEqual(status, 1)
        self.assertIn(f"failed: no image at {self.book.image(1)}", out)
        self.assertNotIn("fetch", out)

    def test_an_unknown_effort_is_refused_before_anything_is_sent(self):
        third = 'beta/small"\nreasoning = '
        edit_settings(self.book.root, third + '"low"', third + '"hgih"')
        calls = []
        with self.assertRaisesRegex(book.BookError, "reader third: reasoning must be one of .*low"):
            quietly(read, book.load(self.book.root), stub(page(), calls=calls))
        self.assertEqual(calls, [])

    def test_two_columns_leave_the_prompt_as_it_was(self):
        self.assertEqual(build_prompt(book.load(BOOK)), TWO_COLUMN_PROMPT)
        edit_settings(self.book.root, "notes =", "columns = 2\nnotes =")
        self.assertEqual(build_prompt(book.load(self.book.root)), TWO_COLUMN_PROMPT)

    def test_one_column_is_said_to_be_one(self):
        edit_settings(self.book.root, "notes =", "columns = 1\nnotes =")
        prompt = build_prompt(book.load(self.book.root))
        self.assertIn("script, in one column.\n\nEach entry is:", prompt)
        self.assertNotIn("left column", prompt)
        self.assertNotIn("right column", prompt)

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
