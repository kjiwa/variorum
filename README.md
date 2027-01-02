# variorum

Reads a scanned dictionary with several vision models, keeps where they agree
and every variant where they differ.

[![check](https://github.com/kjiwa/variorum/actions/workflows/check.yml/badge.svg)](https://github.com/kjiwa/variorum/actions/workflows/check.yml)

It is for printed bilingual dictionaries. This repository holds the tool and no
book: no page image and no transcription.

## Use

Reading costs money: get an [OpenRouter](https://openrouter.ai) key and give it
a spending limit.

```sh
uvx variorum <command> [book directory]
```

The book directory is the current one when left out. It starts as
[`book.toml`](#booktoml) and `images/`, one JPEG per leaf, as `n0000.jpg`.
Each command adds to the directory and skips what is already there, so a
command that stopped is run again.

| Command | Does | Writes |
|---|---|---|
| `fetch` | download the page image of each body leaf from archive.org | `images/n0000.jpg` |
| `read` | have each reader transcribe each page image (needs OPENROUTER_API_KEY) | `readings/<reader>/n0000.json` |
| `merge` | write each page, every entry marked agreed or disputed | `pages/n0000.json` |
| `check` | count what still needs a person; exit 1 if anything does | nothing |

`fetch`, `read` and `merge` exit 1 if a page could not be done. All four exit
2 on an unusable `book.toml` or file, and `fetch` also when `source` is not an
archive.org item.

## book.toml

The least that works:

```toml
body_leaves = [13, 240]
headword_language = "Cornish"
gloss_language = "English"
parts_of_speech = ["n.", "v.", "adj.", "n. pl."]

[readers.sonnet]
model = "openrouter:anthropic/claude-sonnet-5.6"

[readers.helium]
model = "openrouter:google/gemini-helium"
reasoning = "low"
```

Every key in use:

```toml
source = "https://archive.org/details/my-scanned-dictionary"
body_leaves = [13, 240]
headword_language = "Cornish"
gloss_language = "English"
parts_of_speech = ["n.", "v.", "adj.", "n. pl."]
notes = """
A colon joins two forms of one headword.
A full stop is often printed at mid height. Write it as a full stop.
"""

[readers.sonnet]
model = "openrouter:anthropic/claude-sonnet-5.6"

[readers.helium]
model = "openrouter:google/gemini-helium"
reasoning = "low"

[readers.flash]
model = "openrouter:google/gemini-3.8-flash"
reasoning = "low"
unreadable = [118]
```

| Key | | Meaning |
|---|---|---|
| `source` | optional | Web address of the scan. `fetch` downloads from an archive.org item, `https://archive.org/details/<item>`; for any other source, or none, put the images in `images/` yourself |
| `body_leaves` | required | First and last leaf with entries. To try a book on one leaf, give that leaf twice, removing any `unreadable` leaf other than it, then widen the range |
| `headword_language`, `gloss_language` | required | The languages, as the readers are told them |
| `parts_of_speech` | required | The marks the book prints. Readers are told them, and `check` lists any other |
| `notes` | optional | How this book prints things: unusual letters, abbreviations, typographic habits. Added to the prompt |
| `readers.<name>` | two or more | Lowercase letters, digits and hyphens; names the directory under `readings/`. Readers must come from at least two vendors |
| `model` | required | `openrouter:<vendor>/<model>` |
| `reasoning` | optional | Effort, such as `"low"`. Left out, the vendor's default applies, which can cost several times more |
| `unreadable` | optional | Leaves this reader is not sent. See [Settling](#settling) |

No other key is accepted.

## Reading

Each reading records its tokens and, in `cost_usd`, the charge OpenRouter
reported, including earlier failed attempts on that page. A failed attempt adds
only what OpenRouter reported for it, which may be nothing, so the key's usage
on OpenRouter is the measure of what was spent. Models and prices change what a
page costs; read one leaf first (see `body_leaves`) and add up its `cost_usd`
before reading a whole book.

A response that fails or is cut off is recorded with an `error` and read again
the next time `read` runs. When a provider's content filter stopped the
response, the `error` gives the provider's reason.

`read` and `merge` refuse a reading made with another `model` or `reasoning`
than `book.toml` now gives: set it back, or
[read the page again](#settling). A change to `notes`, the languages or
`parts_of_speech` leaves a reading as it is.

## Agreement

`merge` lines up the readers' entries on a leaf by headword. A reading of an
entry is its headword, part of speech and gloss. The entry is `agreed` when
exactly one reading is given by readers from two vendors, and at least one of
the readers giving it did not mark it `uncertain`. Otherwise it is `disputed`, which includes two readers of
one vendor agreeing against the rest. Both kinds carry every reader's variant
under `variants`, `null` where a reader has none. A reader's vendor is the part
of `model` between `openrouter:` and `/`.

Two readings are the same when they differ only in spacing, punctuation or
zero-width joiners, or in encodings that print alike. For Gujarati text that
means two-part vowel signs and an apostrophe standing for the anusvara. The
agreed text is that of the first such reader in `book.toml`, as read, in
Unicode NFC.

A page's `printed_page` is the one value that readers from two vendors give,
`null` when there is none, with each reader's value under `printed_pages`.

`merge` waits until every reader has read a leaf, and never rewrites a page. A
reader that lists the leaf as `unreadable` is not waited for: its variant and
its page number are `null` in the page. The readers left must still come from
two vendors, or the leaf is not merged.

## Checking

`check` prints a count of each of these, then each case with its archive.org
page link, or the image's path when `source` is not an archive.org item:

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
around it. A page with no number, or one not in digits, is passed over. `check`
does not list a lasting change of numbering, or any number in a book with fewer
than three numbered pages. It does list a number the book itself misprints.

## Settling

- **An entry:** in `pages/n0000.json`, add `headword`, `pos` and `gloss` to the
  disputed entry and set its `status` to `agreed`.
- **A page number:** edit `printed_page` in the page.
- **A leaf to merge again:** delete its page and run `merge`. Edits made to that
  page are lost.
- **A page to read again:** delete the reader's file under `readings/` and run
  `read`, then merge the leaf again.
- **A leaf a reader fails on every time,** as when its provider's content filter
  stops it there: add the leaf to that reader's `unreadable`. `read` no longer
  sends it, and [Agreement](#agreement) says how the leaf is merged without that
  reader.

## License

[MIT](LICENSE)
