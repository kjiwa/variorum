# Changelog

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
