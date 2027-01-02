# variorum

Reads a scanned dictionary with several vision models, keeps where they agree
and every variant where they differ.

[![check](https://github.com/kjiwa/variorum/actions/workflows/check.yml/badge.svg)](https://github.com/kjiwa/variorum/actions/workflows/check.yml)

It is for printed bilingual dictionaries set in one or two columns. This
repository holds the tool and no book: no page image and no transcription.

## Use

```sh
uvx variorum <command> <book directory>
```

A book directory starts as `book.toml` and `images/`, one JPEG per leaf, as
`n0000.jpg`. For a book that is an archive.org item, `fetch` fills `images/`.
Each command adds to the directory and skips what is already there, so a
command that stopped is run again.

| Command | Does | Writes |
|---|---|---|
| `fetch` | downloads one page image per body leaf from archive.org | `images/n0000.jpg` |
| `read` | has each reader transcribe each image | `readings/<reader>/n0000.json` |
| `merge` | marks each entry agreed or disputed | `pages/n0000.json` |
| `check` | counts what still needs a person | nothing |

`fetch`, `read` and `merge` exit 1 if a page could not be done. All four exit
2 on an unusable `book.toml` or file.

## book.toml

Every key is required except `archive_org`, `columns` and a reader's
`reasoning` and `unreadable`, and no other key is accepted. Leave out
`archive_org` for a book that is not on archive.org, and put its page images in
`images/` yourself. `fetch` has nothing to download for such a book and exits 2.

```toml
archive_org = "my-scanned-dictionary"  # the item fetch downloads
columns = 2                            # 1 or 2 to a page; 2 if left out
body_leaves = [13, 240]                # first and last leaf with entries
headword_language = "Cornish"
gloss_language = "English"
script = "Latin"
parts_of_speech = ["n.", "v.", "adj.", "n. pl."]
notes = """
How this book prints things, added to the prompt: its abbreviations, unusual
letters and typographic habits.
"""

[readers.sonnet]
model = "openrouter:anthropic/claude-sonnet-5.6"

[readers.helium]
model = "openrouter:google/gemini-helium"
reasoning = "low"

[readers.flash]
model = "openrouter:google/gemini-3.8-flash"
reasoning = "low"
unreadable = [118]                     # body leaves this reader cannot read
```

A reader's name is its directory under `readings/`: lowercase letters, digits
and hyphens. Its vendor is the part of `model` between `openrouter:` and `/`,
and there must be readers from at least two vendors. `read` and `merge` refuse
a reading made with another `model` or `reasoning` than `book.toml` now gives;
delete the file to read that page again.

A reader lists under `unreadable` the leaves it cannot read, as when its
provider's content filter stops it there on every attempt. `read` sends it none
of them.

## Agreement

`merge` lines up the readers' entries on a leaf by headword. An entry is
`agreed` when one reading of its headword, part of speech and gloss is given by
readers from two vendors, no other reading is, and one of those readers did not
mark it `uncertain`. Otherwise it is `disputed`, which includes two readers of
one vendor agreeing against the rest. Both kinds carry every reader's variant
under `variants`, `null` where a reader has none.

Two readings are the same when they differ only in spacing, punctuation or
zero-width joiners, or in encodings that print alike. For Gujarati text that
means two-part vowel signs and an apostrophe standing for the anusvara. The
agreed text is that of the first such reader in `book.toml`, as read, in
Unicode NFC.

A page's `printed_page` is the one value that readers from two vendors give,
`null` when there is none, with each reader's value under `printed_pages`. To
settle a page number, edit `printed_page`.

`merge` waits until every reader has read a leaf, and never rewrites a page. A
reader that lists the leaf as `unreadable` is not waited for: its variant and
its page number are `null` in the page. The readers left must still come from
two vendors, or the leaf is not merged.

To settle a dispute, edit `pages/n0000.json`: add `headword`, `pos` and `gloss`
to the entry and set its `status` to `agreed`. To merge a leaf again, delete
its page.

## Checking

`check` prints a count of each of these, then each case with its archive.org
page link, or the image's path when the book has no archive.org item, and
exits 0 only when all are zero:

- body leaves with no page
- leaves where the readers found different numbers of entries
- leaves a reader lists as `unreadable`, once for each such reader
- printed page numbers no two vendors gave, or that run on from neither the
  numbered page before nor the one after
- part-of-speech marks outside `parts_of_speech`
- agreed headwords out of order within a leaf
- disputed entries

Order is by code point, ignoring case and anything after a colon. Gujarati
anusvara sorts after the consonants and the under-dot is ignored. A real book
may keep a different order in places, so read this count as a list to look at.

A page number is read in the digits of any script, without the punctuation
around it, and a page with no number, or one not in digits, is passed over. A
change of numbering that lasts is not listed, and nor is anything in a book
with fewer than three numbered pages. A number the book itself misprints is.

## Cost

`read` needs an [OpenRouter](https://openrouter.ai) key in
`OPENROUTER_API_KEY`. Give the key a spending limit. Each reading records its
tokens and, in `cost_usd`, the charge OpenRouter reported, including earlier
failed attempts on that page. A failed attempt adds only what OpenRouter
reported for it, which may be nothing, so the key's usage on OpenRouter is the
measure of what was spent. Models and prices change what a page costs; read one
leaf first and add up its `cost_usd` before reading a whole book.

A response that fails or is cut off is recorded with an `error` and read again
the next time `read` runs. When a provider's content filter stopped the
response, the `error` gives the provider's reason; a leaf that stops a reader
every time goes under that reader's `unreadable`.

## License

[MIT](LICENSE)
