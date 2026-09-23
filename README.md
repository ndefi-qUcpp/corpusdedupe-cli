# corpusdedupe-cli

`corpusdedupe-cli` scans a directory of text files and flags paragraphs whose token shingles overlap enough to be considered near-duplicates. It keeps a SQLite index so repeated runs can continue against the same database.

## Quick start

```sh
python -m corpusdedupe corpus/ --shingle 5 --threshold 0.9
```

The command prints a short summary and one line per duplicate. Use `--json` for machine-readable output.

## Flags

| Flag | Default | Purpose |
| --- | --- | --- |
| `corpus` | required | Directory scanned recursively for `.txt`, `.md`, and `.rst` files. |
| `--shingle` | `5` | Number of tokens per shingle. Lower values catch looser matches. |
| `--threshold` | `0.9` | Minimum Jaccard similarity before a paragraph is marked duplicate. |
| `--db` | `.corpusdedupe.sqlite` | SQLite file used to store kept paragraphs and their shingle hashes. |
| `--json` | off | Emit the report as JSON instead of text lines. |

Exit codes:

- `0`: scan completed, with or without duplicates.
- `2`: invalid arguments or corpus path.

## Sample input

`corpus/webhooks.txt`:

```text
Webhook payloads include an event id and a delivery timestamp.

Webhook payloads include an event id and a delivery timestamp.

Retries reuse the same event id so consumers can deduplicate deliveries.
```

Run:

```sh
python -m corpusdedupe corpus/ --shingle 5 --threshold 0.9 --db /tmp/webhooks.sqlite
```

Output:

```text
scanned=3 kept=2 duplicates=1
duplicate webhooks.txt#2 of id=1 similarity=1.0
```

## Tests

```sh
python -m unittest discover -s tests -v
```

`corpusdedupe` uses only the Python standard library and stores its index in SQLite. Paragraphs are split on blank lines; short paragraphs are compared as a single shingle.
