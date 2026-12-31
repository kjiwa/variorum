# Contributing

## Setup and checks

```sh
uv run python -m unittest discover
uv run ruff check
uv run ruff format --check
```

CI runs the suite on Python 3.11, the supported minimum, and 3.15. To run it on
one of them:

```sh
uv run --python 3.11 python -m unittest discover
```

Tests use stub readers and make no network request. `tests/book` is a made-up
book; `tests/book-disputed` is a copy of it with one disputed entry. The
repository holds no page image and no transcription of a real book.

## Scope

variorum is a single-maintainer project with four commands. Bug reports and
fixes are welcome.
