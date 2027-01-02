import re
import tempfile
import unittest
from pathlib import Path

from variorum import book
from variorum.cli import COMMANDS

README = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")


def table(first_heading: str) -> list[list[str]]:
    """The cells of each row of the table whose first column has this heading."""
    lines = iter(README.splitlines())
    for line in lines:
        if line.startswith(f"| {first_heading} |"):
            break
    next(lines, None)
    rows = []
    for line in lines:
        if not line.startswith("|"):
            break
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows


class Readme(unittest.TestCase):
    def test_every_sample_loads(self):
        samples = re.findall(r"^```toml\n(.*?)^```", README, re.MULTILINE | re.DOTALL)
        self.assertTrue(samples)
        for number, sample in enumerate(samples, 1):
            with self.subTest(sample=number), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "book.toml").write_text(sample, encoding="utf-8")
                book.load(root)

    def test_the_key_table_names_the_keys_the_loader_accepts(self):
        named = [name for row in table("Key") for name in re.findall(r"`([^`]+)`", row[0])]
        top = (book.KEYS - {"readers"}) | book.OPTIONAL_KEYS | {"readers.<name>"}
        self.assertEqual(sorted(named), sorted([*top, *book.READER_KEYS]))

    def test_the_command_table_says_what_the_help_says(self):
        does = {row[0].strip("`"): row[1] for row in table("Command")}
        self.assertEqual(does, {name: summary for name, (_, summary) in COMMANDS.items()})
