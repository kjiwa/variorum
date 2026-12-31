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


def entry(headword: str, pos: str, gloss: str) -> dict:
    return {"headword": headword, "pos": pos, "gloss": gloss, "uncertain": False}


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
