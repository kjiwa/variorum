# Changelog

## 0.5.0

Added: the book directory may be left out of a command, and is then the current one. `notes` may be
left out of `book.toml`.

Changed: the `book.toml` key `archive_org` is now `source`, the web address of the scan, and the old
name is refused; replace `archive_org = "<item>"` with
`source = "https://archive.org/details/<item>"`. The keys `script` and `columns` are refused; delete
them. The prompt now asks the readers to take columns in reading order. A blank language or
part-of-speech mark, an empty `parts_of_speech` and an address with a space in it are refused.

Fixed: `check` counts a leaf listed twice under a reader's `unreadable` once.

## 0.4.0

Changed: the `book.toml` key `identifier` is now `archive_org`, and the old name is refused. A
reader's `reasoning` is checked against the known efforts by `read`, the one command that uses it.
`read` reports a missing image by its path for every book.

Fixed: `fetch`, `merge` and `check` no longer load the model library, and start without it.

## 0.3.0

Added: `check` lists printed page numbers that no two vendors gave or that run on from neither
neighbouring page, and a reader's `unreadable` leaves in `book.toml`, which `read` does not send,
`merge` does without and `check` counts.

Changed: `merge` marks an entry disputed when every reader giving the agreed reading marked it
`uncertain`. A page already merged keeps its entries as they are; delete it to merge the leaf again.

Fixed: a response stopped by a provider's content filter is recorded with the provider's reason, and
is never taken as a reading.

## 0.2.0

Added: books with no archive.org item, by leaving out `identifier`, and one-column pages with
`columns = 1`.

## 0.1.0

Added: `fetch`, `read`, `merge` and `check` on a book directory.
