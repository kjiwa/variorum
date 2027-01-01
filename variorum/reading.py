"""read: every configured reader's transcription of every page image."""

import asyncio
from collections.abc import Callable

import pydantic_ai
from pydantic import BaseModel, ConfigDict
from pydantic_ai import Agent, BinaryContent, NativeOutput
from pydantic_ai.capabilities import RaiseContentFilterError
from pydantic_ai.exceptions import ContentFilterError
from pydantic_ai.models import Model
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai.usage import RunUsage

from variorum.book import PROVIDER, Book, BookError, Reader, read_json, write_json

# The command owns its output.
pydantic_ai.BANNER_ENABLED = False

MAX_TOKENS = 16000
TIMEOUT = 900
WORKERS = 4

SYSTEM = "You transcribe scanned pages of a printed dictionary exactly as printed."

LAYOUTS = {
    1: "in one column.",
    2: "in two columns. Read the left column from top to bottom, then the right column.",
}

PROMPT = """\
This is one page of a {headword}-{gloss} dictionary printed in {script} script, {layout}

Each entry is: a {headword} headword in bold (it may be several words), then one or more \
part-of-speech abbreviations, then a {gloss} gloss that may wrap onto indented continuation lines. \
The book's part-of-speech abbreviations include: {parts}

Transcribe every entry verbatim in the script it is printed in. Do not translate, transliterate, \
normalise spelling or correct apparent errors: a {headword} headword need not be a standard \
{gloss} word. Join a gloss that wraps over several lines into one string, and rejoin a word \
hyphenated across a line break. Ignore the running header, the page number, watermark text and \
handwriting, except that printed_page is the printed page number at the top of the page in the \
digits as printed, or an empty string if there is none. If you cannot read a character with \
confidence, give your best reading and set uncertain to true for that entry.

{notes}"""


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headword: str
    pos: str
    gloss: str
    uncertain: bool


class Page(BaseModel):
    model_config = ConfigDict(extra="forbid")

    printed_page: str
    entries: list[Entry]


def build_prompt(book: Book) -> str:
    return PROMPT.format(
        headword=book.headword_language,
        gloss=book.gloss_language,
        script=book.script,
        layout=LAYOUTS[book.columns],
        parts=", ".join(book.parts_of_speech),
        notes=book.notes.strip(),
    ).strip()


def openrouter_model(reader: Reader, http_client=None) -> Model:
    provider = OpenRouterProvider(http_client=http_client)
    # A request the client sends again may be charged again and is recorded once.
    provider.client.max_retries = 0
    return OpenRouterModel(reader.model.removeprefix(PROVIDER), provider=provider)


def _agent(model: Model, reader: Reader) -> Agent:
    settings = {"max_tokens": MAX_TOKENS, "timeout": TIMEOUT}
    if reader.reasoning:
        settings["openrouter_reasoning"] = {"effort": reader.reasoning}
    return Agent(
        model,
        output_type=NativeOutput(Page, name="page"),
        instructions=SYSTEM,
        model_settings=settings,
        # Text that a provider's content filter cut short is otherwise taken as the answer.
        capabilities=[RaiseContentFilterError()],
        # A retry is another charge; a rerun of the command is the retry.
        retries=0,
    )


async def _transcribe(agent: Agent, prompt: str, image: bytes, usage: RunUsage) -> Page:
    if not image.startswith(b"\xff\xd8"):
        raise ValueError("the image is not a JPEG")
    content = [prompt, BinaryContent(data=image, media_type="image/jpeg")]
    result = await agent.run(content, usage=usage)
    if result.response.finish_reason == "length":
        raise ValueError("the response was cut off at the token limit")
    return result.output


async def _read_page(book: Book, reader: Reader, agent: Agent, prompt: str, leaf: int) -> bool:
    target = book.reading(reader.name, leaf)
    spent = read_json(target).get("cost_usd") if target.exists() else None
    record = {"leaf": leaf, "model": reader.model, "reasoning": reader.reasoning}
    usage = RunUsage()
    try:
        page = await _transcribe(agent, prompt, book.image(leaf).read_bytes(), usage)
        record |= page.model_dump()
    except ContentFilterError as error:
        # As a string this error carries the whole response; its message is the provider's reason.
        record["error"] = f"{type(error).__name__}: {error.message}"
    except Exception as error:  # whatever failed is recorded so that a rerun retries the page
        record["error"] = f"{type(error).__name__}: {error}"
    record["input_tokens"] = usage.input_tokens
    record["output_tokens"] = usage.output_tokens
    cost = None if usage.cost is None else float(usage.cost)
    if spent is not None:
        cost = spent + (cost or 0)
    record["cost_usd"] = cost
    write_json(target, record)
    outcome = f"failed: {record['error']}" if "error" in record else f"{len(page.entries)} entries"
    print(f"leaf {leaf}, {reader.name}: {outcome}", flush=True)
    return "error" not in record


def succeeded(book: Book, reader: str, leaf: int) -> dict | None:
    """The reading, unless there is none or it records a failure."""
    path = book.reading(reader, leaf)
    if not path.exists():
        return None
    record = read_json(path)
    return None if "error" in record else record


def refuse_stale(book: Book) -> None:
    """Stop before a reading made with other settings is counted under these."""
    for leaf in book.leaves:
        for reader in book.readers:
            record = succeeded(book, reader.name, leaf)
            if record is None:
                continue
            for key, now in (("model", reader.model), ("reasoning", reader.reasoning)):
                if record.get(key) != now:
                    raise BookError(
                        f"{book.reading(reader.name, leaf)}: read with {key} {record.get(key)!r}, "
                        f"book.toml has {now!r}; delete the file to read it again"
                    )


def _pending(book: Book) -> tuple[list[tuple[Reader, int]], int]:
    """The pages still to read, and how many cannot be read for want of an image."""
    pending, without_image = [], 0
    for leaf in book.leaves:
        for reader in book.readers:
            if leaf in reader.unreadable:
                print(f"leaf {leaf}, {reader.name}: skipped, unreadable")
            elif succeeded(book, reader.name, leaf) is not None:
                print(f"leaf {leaf}, {reader.name}: skipped, reading exists")
            elif not book.image(leaf).exists():
                without_image += 1
                image = book.image(leaf)
                hint = "; run fetch first" if book.identifier is not None else f" at {image}"
                print(f"leaf {leaf}, {reader.name}: failed: no image{hint}")
            else:
                pending.append((reader, leaf))
    return pending, without_image


async def _read_all(
    book: Book, pending: list[tuple[Reader, int]], make_model: Callable[[Reader], Model]
) -> int:
    agents = {reader: _agent(make_model(reader), reader) for reader, _ in pending}
    prompt = build_prompt(book)
    slots = asyncio.Semaphore(WORKERS)

    async def one(reader: Reader, leaf: int) -> bool:
        async with slots:
            return await _read_page(book, reader, agents[reader], prompt, leaf)

    results = await asyncio.gather(*(one(reader, leaf) for reader, leaf in pending))
    return results.count(False)


def read(book: Book, make_model: Callable[[Reader], Model] = openrouter_model) -> int:
    refuse_stale(book)
    pending, without_image = _pending(book)
    failed = asyncio.run(_read_all(book, pending, make_model))
    return 1 if failed or without_image else 0
