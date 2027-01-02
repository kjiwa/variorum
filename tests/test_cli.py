import contextlib
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from tests.support import BOOK, copy_book, drop_archive_org, quietly
from variorum.cli import main

# A fresh interpreter, because tests.support imports the model library itself.
WITHOUT_MODELS = """
import sys
from variorum.cli import main
status = main(sys.argv[1:])
sys.exit("pydantic_ai was imported" if "pydantic_ai" in sys.modules else status)
"""


class Cli(unittest.TestCase):
    def test_check_exits_zero_on_the_clean_book(self):
        status, _ = quietly(main, ["check", str(BOOK)])
        self.assertEqual(status, 0)

    def test_the_book_directory_defaults_to_the_current_one(self):
        with contextlib.chdir(BOOK):
            status, out = quietly(main, ["check"])
        self.assertEqual((status, out), quietly(main, ["check", str(BOOK)]))

    def test_fetch_exits_two_without_an_archive_org_item(self):
        root = copy_book(self)
        drop_archive_org(root)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(main(["fetch", str(root)]), 2)
        self.assertIn("images/", err.getvalue())
        self.assertEqual(err.getvalue().count("\n"), 1)

    def test_only_read_loads_the_model_library(self):
        # The image is there and the page is not, so fetch downloads nothing and merge writes.
        root = copy_book(self, without=("pages",))
        for command in ("fetch", "merge", "check"):
            with self.subTest(command=command):
                done = subprocess.run(
                    [sys.executable, "-c", WITHOUT_MODELS, command, str(root)],
                    cwd=Path(__file__).parent.parent,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(done.returncode, 0, done.stderr)

    def test_errors_are_one_line_and_exit_two(self):
        cases = (["check", "no-such-directory"], ["read", str(BOOK)])
        for argv in cases:
            err = io.StringIO()
            with contextlib.redirect_stderr(err), mock.patch.dict(os.environ, clear=True):
                self.assertEqual(main(argv), 2)
            self.assertEqual(err.getvalue().count("\n"), 1)
