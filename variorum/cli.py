"""variorum <command> [book directory]."""

import argparse
import os
import sys
from pathlib import Path

from variorum import book
from variorum.archive import fetch
from variorum.checks import check
from variorum.collate import merge


def _read(loaded: book.Book) -> int:
    if not os.environ.get("OPENROUTER_API_KEY"):
        raise book.BookError("set OPENROUTER_API_KEY to an OpenRouter key")
    # The model library takes most of a second to import, and only this command uses it.
    from variorum.reading import read

    return read(loaded)


COMMANDS = {
    "fetch": (fetch, "download the page image of each body leaf, when source is on archive.org"),
    "read": (_read, "have each reader transcribe each page image (needs OPENROUTER_API_KEY)"),
    "merge": (merge, "write each page, every entry marked agreed or disputed"),
    "check": (check, "count what still needs a person; exit 1 if anything does"),
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="variorum",
        description="Read a scanned dictionary with several models and keep where they agree.",
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    for name, (_, summary) in COMMANDS.items():
        command = commands.add_parser(name, help=summary, description=summary)
        command.add_argument(
            "book",
            nargs="?",
            type=Path,
            default=Path("."),
            help="directory holding book.toml (default: .)",
        )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return COMMANDS[args.command][0](book.load(args.book))
    except book.BookError as error:
        print(f"variorum: {error}", file=sys.stderr)
        return 2
