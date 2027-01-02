"""Stub readers over the synthetic book; nothing here reaches the network."""

import contextlib
import io
import json
import shutil
import tempfile
from decimal import Decimal
from pathlib import Path

from pydantic_ai import models
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.profiles import ModelProfile
from pydantic_ai.usage import RequestUsage

from variorum import book

models.ALLOW_MODEL_REQUESTS = False

BOOK = Path(__file__).parent / "book"
ENTRIES = [
    ("blen", "n.", "a small grey stone"),
    ("crait", "v.", "to fold twice"),
    ("dovu", "adj.", "slow to cool"),
    ("fimble", "n.", "a lid without a pot"),
    ("grusk", "v.", "to walk on gravel"),
    ("hapo", "adj.", "nearly round"),
]


def entry(headword: str, pos: str, gloss: str, uncertain: bool = False) -> dict:
    return {"headword": headword, "pos": pos, "gloss": gloss, "uncertain": uncertain}


def page(entries=ENTRIES) -> str:
    return json.dumps({"printed_page": "1", "entries": [entry(*e) for e in entries]})


def stub(text: str, finish_reason: str = "stop", calls: list | None = None):
    """A make_model for read() whose every reader answers with this text."""

    def answer(messages, info):
        if calls is not None:
            calls.append(messages)
        usage = RequestUsage(input_tokens=100, output_tokens=50, cost=Decimal("0.01"))
        return ModelResponse(parts=[TextPart(text)], finish_reason=finish_reason, usage=usage)

    profile = ModelProfile(supports_json_schema_output=True)
    return lambda reader: FunctionModel(answer, profile=profile)


def quietly(command, *args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        status = command(*args)
    return status, out.getvalue()


def copy_book(case, *, without=()) -> Path:
    directory = tempfile.TemporaryDirectory()
    case.addCleanup(directory.cleanup)
    root = Path(directory.name) / "book"
    shutil.copytree(BOOK, root, ignore=shutil.ignore_patterns(*without))
    return root


def edit_settings(root: Path, old: str, new: str) -> None:
    path = root / "book.toml"
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new))


SOURCE = "https://archive.org/details/synthetic-book"


def drop_source(root: Path) -> None:
    edit_settings(root, f'source = "{SOURCE}"\n', "")


def mark_unreadable(root: Path, model: str) -> None:
    """List leaf 1 as unreadable under the reader of this model."""
    line = f'model = "openrouter:{model}"'
    edit_settings(root, line, f"{line}\nunreadable = [1]")


def assert_refuses_stale_readings(case, command):
    """A reading by a model or effort that book.toml no longer names stops the command."""
    changes = (("openrouter:beta/large", "openrouter:gamma/large"), ('"low"', '"high"'))
    for old, new in changes:
        with case.subTest(new=new):
            root = copy_book(case, without=("pages",))
            toml = root / "book.toml"
            toml.write_text(toml.read_text().replace(old, new, 1))
            changed = book.load(root)
            before = changed.reading("second", 1).read_text()
            with case.assertRaisesRegex(
                book.BookError, r"second.n0001\.json: .*set it back, or delete"
            ):
                quietly(command, changed)
            case.assertEqual(changed.reading("second", 1).read_text(), before)
            case.assertFalse(changed.page(1).exists())
