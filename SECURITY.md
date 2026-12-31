# Security

`fetch` downloads page images from archive.org. `read` sends each page image
and the prompt built from `book.toml` to OpenRouter, with the key in
`OPENROUTER_API_KEY`; the key is not written to any file. Give it a key with a
spending limit. Everything the commands write stays in the book directory.
There is no telemetry.

## Reporting a vulnerability

Please use
[GitHub's private vulnerability reporting](https://github.com/kjiwa/variorum/security/advisories/new)
for this repository rather than opening a public issue.
