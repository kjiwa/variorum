import contextlib
import io
import os
import unittest
from unittest import mock

from tests.support import BOOK, quietly
from variorum.cli import main


class Cli(unittest.TestCase):
    def test_check_exits_zero_on_the_clean_book(self):
        status, _ = quietly(main, ["check", str(BOOK)])
        self.assertEqual(status, 0)

    def test_errors_are_one_line_and_exit_two(self):
        cases = (["check", "no-such-directory"], ["read", str(BOOK)])
        for argv in cases:
            err = io.StringIO()
            with contextlib.redirect_stderr(err), mock.patch.dict(os.environ, clear=True):
                self.assertEqual(main(argv), 2)
            self.assertEqual(err.getvalue().count("\n"), 1)
