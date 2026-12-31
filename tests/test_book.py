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

    def test_refuses_what_it_would_otherwise_ignore_or_get_wrong(self):
        self.assert_refused("script", "scrpit", "missing script")
        self.assert_refused("notes =", "extra = 1\nnotes =", "unknown keys extra")
        self.assert_refused('reasoning = "low"', 'effort = "low"', "unknown keys effort")
        self.assert_refused("openrouter:alpha/large", "alpha/large", "model must be")
        self.assert_refused("openrouter:alpha", "openrouter:beta", "two vendors")
        self.assert_refused("[1, 1]", "[2, 1]", "body_leaves")
