import unittest

from tests.support import BOOK, SOURCE, copy_book, edit_settings, mark_unreadable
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

    def test_notes_may_be_left_out(self):
        root = copy_book(self)
        edit_settings(root, 'notes = "A headword is printed before its part of speech."\n', "")
        self.assertEqual(book.load(root).notes, "")

    def test_refuses_a_blank_language_or_mark(self):
        cases = (
            ('"Exemplish"', '""', "headword_language"),
            ('"Exemplish"', '" "', "headword_language"),
            ('"Sample"', '""', "gloss_language"),
            ('"Sample"', '" "', "gloss_language"),
            ('"v.",', '"",', "parts_of_speech"),
            ('"v.",', '" ",', "parts_of_speech"),
        )
        for old, new, message in cases:
            with self.subTest(key=message, new=new):
                self.assert_refused(old, new, message)

    def test_refuses_an_empty_set_of_marks(self):
        self.assert_refused('["n.", "v.", "adj."]', "[]", "parts_of_speech")

    def test_refuses_the_keys_the_page_image_answers(self):
        for key, value in (("script", '"Latin"'), ("columns", "1")):
            with self.subTest(key=key):
                self.assert_refused("notes =", f"{key} = {value}\nnotes =", f"unknown keys {key}")

    def test_a_reader_lists_the_leaves_it_cannot_read(self):
        self.assertEqual([r.unreadable for r in book.load(BOOK).readers], [(), (), ()])
        root = copy_book(self)
        mark_unreadable(root, "beta/small")
        loaded = book.load(root)
        self.assertEqual([r.unreadable for r in loaded.readers], [(), (), (1,)])
        self.assertEqual([r.name for r in loaded.readers_of(1)], ["first", "second"])

    def test_refuses_unreadable_that_is_not_leaves_of_the_body(self):
        model = 'model = "openrouter:beta/small"'
        for leaves in ("1", '["1"]', "[true]", "[1.0]", "[0]", "[1, 2]"):
            with self.subTest(leaves=leaves):
                self.assert_refused(model, f"{model}\nunreadable = {leaves}", "third: unreadable")

    def test_refuses_a_source_that_is_not_a_web_address(self):
        values = (
            "5",
            '""',
            '" "',
            '"synthetic-book"',
            '"archive.org/details/synthetic-book"',
            '"ftp://archive.org/details/synthetic-book"',
            '"https://"',
            '"https:///details/synthetic-book"',
            '"https://[archive.org"',
            '"https://archive.org/details/synthetic-book "',
            '" https://archive.org/details/synthetic-book"',
            '"https://archive.org/details/synthetic book"',
        )
        for value in values:
            with self.subTest(value=value):
                self.assert_refused(f'"{SOURCE}"', value, "book.toml")

    def test_takes_a_source_on_any_host(self):
        for source in ("http://example.org/scan", "https://example.org"):
            with self.subTest(source=source):
                root = copy_book(self)
                edit_settings(root, SOURCE, source)
                self.assertEqual(book.load(root).source, source)

    def test_refuses_a_value_of_the_wrong_type(self):
        cases = (
            ("body_leaves = [1, 1]", "body_leaves = 13", "body_leaves"),
            ("body_leaves = [1, 1]", "body_leaves = [true, 1]", "body_leaves"),
            ('notes = "', 'notes = 5 # "', "notes"),
            ('parts_of_speech = ["n.", "v.", "adj."]', 'parts_of_speech = "n."', "parts_of_speech"),
            ('parts_of_speech = ["n.", "v.", "adj."]', "parts_of_speech = [1]", "parts_of_speech"),
            ('model = "openrouter:alpha/large"', "model = 5", "model"),
            ('reasoning = "low"', "reasoning = 5", "reasoning must be a string"),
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
        self.assert_refused("gloss_language", "gloss_langauge", "missing gloss_language")
        self.assert_refused("notes =", "extra = 1\nnotes =", "unknown keys extra")
        self.assert_refused('reasoning = "low"', 'effort = "low"', "unknown keys effort")
        self.assert_refused("openrouter:alpha/large", "alpha/large", "model must be")
        self.assert_refused("openrouter:alpha", "openrouter:beta", "two vendors")
        self.assert_refused("[1, 1]", "[2, 1]", "body_leaves")
