import unittest

from tests.support import BOOK, copy_book
from variorum import book


class Load(unittest.TestCase):
    def assert_refused(self, old: str, new: str, message: str):
        root = copy_book(self)
        path = root / "book.toml"
        path.write_text(path.read_text().replace(old, new))
        with self.assertRaisesRegex(book.BookError, message):
            book.load(root)

    def test_loads(self):
        loaded = book.load(BOOK)
        self.assertEqual(loaded.leaves, range(1, 2))
        self.assertEqual([r.vendor for r in loaded.readers], ["alpha", "beta", "beta"])

    def test_refuses_a_value_of_the_wrong_type(self):
        cases = (
            ("body_leaves = [1, 1]", "body_leaves = 13", "body_leaves"),
            ("body_leaves = [1, 1]", "body_leaves = [true, 1]", "body_leaves"),
            ('notes = "', 'notes = 5 # "', "notes"),
            ('parts_of_speech = ["n.", "v.", "adj."]', 'parts_of_speech = "n."', "parts_of_speech"),
            ('parts_of_speech = ["n.", "v.", "adj."]', "parts_of_speech = [1]", "parts_of_speech"),
            ('model = "openrouter:alpha/large"', "model = 5", "model"),
            ('reasoning = "low"', 'reasoning = "hgih"', "reasoning"),
        )
        for old, new, message in cases:
            with self.subTest(new=new):
                self.assert_refused(old, new, message)

    def test_refuses_readers_that_are_not_tables(self):
        for readers in ('readers = "sonnet"', 'readers.first = "sonnet"'):
            with self.subTest(readers=readers):
                root = copy_book(self)
                path = root / "book.toml"
                settings = path.read_text().split("[readers.first]")[0]
                path.write_text(settings + readers + "\n")
                with self.assertRaisesRegex(book.BookError, "reader"):
                    book.load(root)

    def test_refuses_a_file_that_is_not_utf8(self):
        root = copy_book(self)
        (root / "book.toml").write_bytes(b"\xff")
        with self.assertRaisesRegex(book.BookError, "book.toml"):
            book.load(root)

    def test_reader_names_cannot_collide_on_any_filesystem(self):
        for name in ("First", "a_b"):
            with self.subTest(name=name):
                self.assert_refused("[readers.first]", f"[readers.{name}]", "lowercase")

    def test_refuses_what_it_would_otherwise_ignore_or_get_wrong(self):
        self.assert_refused("script", "scrpit", "missing script")
        self.assert_refused("notes =", "extra = 1\nnotes =", "unknown keys extra")
        self.assert_refused('reasoning = "low"', 'effort = "low"', "unknown keys effort")
        self.assert_refused("openrouter:alpha/large", "alpha/large", "model must be")
        self.assert_refused("openrouter:alpha", "openrouter:beta", "two vendors")
        self.assert_refused("[1, 1]", "[2, 1]", "body_leaves")
