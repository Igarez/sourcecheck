# sourcecheck

[![tests](https://github.com/Igarez/sourcecheck/actions/workflows/ci.yml/badge.svg)](https://github.com/Igarez/sourcecheck/actions/workflows/ci.yml)
[![license](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
![python](https://img.shields.io/badge/python-3.10%2B-blue.svg)

**Deterministic citation checking for LLM-extracted data.** Every claim must carry its source,
and every quote must appear verbatim in that source. No model calls.

When a language model extracts facts from laws, reports or contracts, it sometimes invents a
quote or rounds it: *"2,000 workers"* where the document says *"more than 1,500"*. Asking a second
model to check the first one moves the problem instead of solving it. `sourcecheck` reads the
source itself and looks for the quote character by character.

## The three checks

| | Check | Fails when |
|---|---|---|
| 1 | **The claim is complete** | a claim marked `verified` has no source, date or quote, or the date is not ISO |
| 2 | **The quote is in the source** | the quote does not appear in the source document (text, HTML or PDF). The report shows the closest passage, where it is, and how many words of the quote it holds |
| 3 | **The claim has not changed since it was verified** | someone edited the claim after it was stamped, so it needs a new review |

## Quickstart

```bash
pip install "sourcecheck[pdf] @ git+https://github.com/Igarez/sourcecheck"
git clone https://github.com/Igarez/sourcecheck && cd sourcecheck
sourcecheck examples/vmos/claims.json
```

```
✓ vmos-workers           complete · quote found (line 6) · unchanged since verified
✓ sierra-grande-locals   complete · quote found (line 8) · unchanged since verified
✗ vmos-workers-rounded   the quote is not in the source
                         cited:   «La obra emplea a 2.000 trabajadores, con un 80% de mano de obra local.»
                         closest: «La obra emplea actualmente a más de 1.500 trabajadores de manera simultánea en sus distintos frentes, con un 80% de mano de obra rionegrina.» (line 6)
                         12 of 14 words match, in order · only an exact match is accepted
· vmos-peak              no quote to check
2 of 3 passed · 1 without a quote
```

The example uses a real press release from the government of Río Negro, Argentina. The third
claim is what a model typically writes: the right topic, the right percentage, a rounded number
and a paraphrase presented as a quote. It is rejected, and the report shows what the source
actually says.

## The claims file

```json
{
  "sources": {
    "rn-press-vmos": {
      "path": "sources/rn-press-vmos.txt",
      "url": "https://prensa.rionegro.gov.ar/articulo/60021/...",
      "title": "Más de 30 intendentes recorrieron el proyecto VMOS en Punta Colorada"
    }
  },
  "claims": [
    {
      "id": "vmos-workers",
      "text": "The VMOS oil pipeline works employ more than 1,500 people at the same time, 80% of them from Río Negro.",
      "source": "rn-press-vmos",
      "date": "2026-07-01",
      "confidence": "verified",
      "quote": "La obra emplea actualmente a más de 1.500 trabajadores de manera simultánea en sus distintos frentes, con un 80% de mano de obra rionegrina.",
      "fingerprint": "75d098a882e0"
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `id` | unique name of the claim |
| `text` | what the claim says, in your own words |
| `value` | optional structured value (number, object); it is part of the fingerprint |
| `source` | id of an entry in `sources`, or of a file in the `--sources` folder |
| `date` | date of the fact: `YYYY`, `YYYY-MM` or `YYYY-MM-DD` |
| `confidence` | any label; claims at the required level (default `verified`) must be complete |
| `quote` | the exact words of the source that support the claim |
| `fingerprint` | written by `sourcecheck stamp`; do not edit by hand |

A source is a local file (`path`, relative to the claims file), a file named `<id>.txt|.html|.pdf`
inside the `--sources` folder, or a `url` downloaded with `--fetch`. Downloads are cached in
`.sourcecheck-cache/` together with the time they were fetched and their SHA-256, so the exact
bytes a quote was checked against can be shown later.

## What counts as "the same text"

Only differences that never change meaning are erased before comparing:

- Unicode compatibility forms, non-breaking spaces and runs of whitespace
- typographic quotes and dashes (`“ ” « » – —` count as `" -`)
- soft hyphens, zero-width characters, and words split by a line break (`trabaja-` / `dores`)

Words, digits and punctuation are kept: `1.500` never matches `1,500`, and `80%` never matches
inside `180%`. Case and accents count unless you pass `--ignore-case` or `--ignore-accents`.

A quote may skip text with `...`, `…`, `[...]` or `(...)`. Each fragment must appear in the
source, in order.

## Command line

```
sourcecheck [check] CLAIMS [--sources DIR] [--fetch] [--refresh] [--cache DIR]
                           [--require LEVEL] [--ignore-case] [--ignore-accents]
                           [--json] [--no-color]
sourcecheck stamp CLAIMS [same options]
```

- `check` (the default) reports every claim and exits with `0` if all pass, `1` if any fails and
  `2` if the claims file cannot be read. That makes it a drop-in step for CI.
- `stamp` is the explicit "I reviewed this" step: it records the fingerprint of every claim whose
  fields and quote pass, including claims that changed since their last stamp.
- `--json` prints the full result, including the closest passage of every failed quote.

## Python

```python
from pathlib import Path
from sourcecheck import Document, Options, check_file, find_quote

for result in check_file(Path("claims.json"), Options(fetch=True)):
    print(result.id, result.status, [p.code for p in result.problems])

doc = Document.from_text(open("law.txt", encoding="utf-8").read())
print(find_quote("con un 80% de mano de obra rionegrina", doc))
```

## Where it comes from

`sourcecheck` grew out of the verification pipeline of [Despegue](https://despegueargentina.com),
a public observatory of large investments in Argentina, where every published claim marked as
verified carries the exact sentence of its primary source.

## Development

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"   # .venv\Scripts\pip on Windows
pytest
ruff check . && ruff format --check .
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
