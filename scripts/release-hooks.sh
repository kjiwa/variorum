# shellcheck shell=sh
# Sourced by `gh cut`; see https://github.com/kjiwa/gh-cut.

release_version() {
  sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml | head -n1
}

release_bump() {
  if ! printf '%s\n' "$1" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$'; then
    printf 'release_bump: %s is not MAJOR.MINOR.PATCH\n' "$1" >&2
    return 1
  fi
  sed "s/^version = \".*\"\$/version = \"$1\"/" pyproject.toml >"pyproject.toml.tmp.$$"
  mv -f "pyproject.toml.tmp.$$" pyproject.toml
  # uv.lock records the project's own version.
  uv lock
}

release_checks() {
  uv run --locked python -m unittest discover
  uv run --locked ruff check
  uv run --locked ruff format --check
}
