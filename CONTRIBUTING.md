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

## Releasing

```sh
gh extension install kjiwa/gh-cut
gh cut [--dry-run] <version>
```

`<version>` is bare (`0.1.0`, not `v0.1.0`). Run it on a clean, synced `main`.
[gh-cut](https://github.com/kjiwa/gh-cut) reads the version, bump, and checks from
`scripts/release-hooks.sh`. It runs the unit tests and the ruff checks (not the
rest of CI), opens a `release-<version>` PR with the version bump in
`pyproject.toml` and `uv.lock`, waits for its checks, and squash-merges it. It
then tags the merged commit and creates the GitHub release from the matching
`CHANGELOG.md` section, so the version needs a `## <version>` heading there
before you run it; drop `(unreleased)` from the heading. The section lists
user-visible changes only, one `Added:`, `Changed:`, or `Fixed:` paragraph each.
If the bump is already on `main`, it skips the PR and only tags and releases,
so a run that stopped after the merge can be repeated. `--dry-run` runs every
check and prints each mutating command instead of running it.

The release event triggers `publish.yml`, which re-runs `gh cut check` (the
tag, its title, and the `CHANGELOG.md` heading must all agree) before building
and publishing to PyPI.

## Scope

variorum is a single-maintainer project with four commands. Bug reports and
fixes are welcome.
