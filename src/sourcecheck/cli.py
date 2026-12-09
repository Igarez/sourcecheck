"""Command line: ``sourcecheck check claims.json`` and ``sourcecheck stamp claims.json``."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .check import ClaimResult, Options, check_file, stamp_file
from .match import compare_words
from .normalize import normalize, split_elisions

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2


class _Style:
    def __init__(self, color: bool, unicode_ok: bool) -> None:
        self.color = color
        self.ok = "✓" if unicode_ok else "OK"
        self.bad = "✗" if unicode_ok else "FAIL"
        self.skip = "·" if unicode_ok else "-"
        self.sep = " · " if unicode_ok else " | "
        self.lq, self.rq = ("«", "»") if unicode_ok else ('"', '"')

    def paint(self, text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.color else text

    def green(self, t: str) -> str:
        return self.paint(t, "32")

    def red(self, t: str) -> str:
        return self.paint(t, "31")

    def dim(self, t: str) -> str:
        return self.paint(t, "2")

    def yellow(self, t: str) -> str:
        return self.paint(t, "33")


def _style(stream, no_color: bool) -> _Style:
    color = not no_color and "NO_COLOR" not in os.environ and stream.isatty()
    try:
        "✓✗·«»".encode(stream.encoding or "ascii")
        unicode_ok = True
    except (UnicodeEncodeError, LookupError):
        unicode_ok = False
    return _Style(color, unicode_ok)


def _word_diff(quote: str, passage: str, s: _Style) -> tuple[str, str]:
    """Both texts with the words that differ highlighted (red in the quote, green in the source)."""
    q = " ".join(split_elisions(normalize(quote))).split()
    p = passage.split()
    q_out, p_out = [], []
    for tag, i1, i2, j1, j2 in compare_words(q, p).get_opcodes():
        if tag == "equal":
            q_out += q[i1:i2]
            p_out += p[j1:j2]
        else:
            q_out += [s.red(w) for w in q[i1:i2]]
            p_out += [s.green(w) for w in p[j1:j2]]
    return " ".join(q_out), " ".join(p_out)


def _print_result(r: ClaimResult, s: _Style, width: int) -> None:
    name = r.id.ljust(width)
    if r.status == "skip":
        print(f"{s.dim(s.skip)} {name}   {s.dim('no quote to check')}")
        return
    if r.status == "pass":
        parts = ["complete", f"quote found ({r.location})" if r.location else "quote found"]
        parts.append("unchanged since verified" if r.stamped else "not stamped yet")
        print(f"{s.green(s.ok)} {name}   {s.sep.join(parts)}")
        return
    print(f"{s.red(s.bad)} {name}   {'; '.join(p.message for p in r.problems)}")
    if r.closest and r.quote:
        cited, closest = _word_diff(r.quote, r.closest.text, s)
        pad = " " * (width + 5)
        print(f"{pad}cited:   {s.lq}{cited}{s.rq}")
        print(f"{pad}closest: {s.lq}{closest}{s.rq} ({r.closest.location})")
        c = r.closest
        note = (
            f"{c.matched_words} of {c.quote_words} words match, in order"
            f"{s.sep}only an exact match is accepted"
        )
        print(f"{pad}{s.yellow(note)}")


def _summary(results: list[ClaimResult]) -> dict[str, int]:
    counts = {"pass": 0, "fail": 0, "skip": 0}
    for r in results:
        counts[r.status] += 1
    return counts


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sourcecheck",
        description="Check that every quote in a claims file appears verbatim in its source.",
    )
    parser.add_argument("--version", action="version", version=f"sourcecheck {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("check", "run the checks and report (default command)"),
        ("stamp", "record the current text of every passing claim as verified"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("claims", type=Path, help="claims file (JSON)")
        p.add_argument("--sources", type=Path, help="folder with source files named <source-id>.*")
        p.add_argument("--fetch", action="store_true", help="download sources that only have a url")
        p.add_argument("--refresh", action="store_true", help="download again even if cached")
        p.add_argument(
            "--cache",
            type=Path,
            default=Path(".sourcecheck-cache"),
            help="where downloads are kept (default: .sourcecheck-cache)",
        )
        p.add_argument(
            "--require",
            action="append",
            metavar="LEVEL",
            help="confidence level that must be complete (default: verified; repeatable)",
        )
        p.add_argument("--ignore-case", action="store_true", help="match regardless of case")
        p.add_argument("--ignore-accents", action="store_true", help="match regardless of accents")
        p.add_argument("--json", action="store_true", help="machine-readable output")
        p.add_argument("--no-color", action="store_true", help="plain output")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in {"check", "stamp", "-h", "--help", "--version"}:
        argv.insert(0, "check")
    args = _build_parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    options = Options(
        require=frozenset(args.require or ["verified"]),
        sources_dir=args.sources,
        fetch=args.fetch,
        refresh=args.refresh,
        cache_dir=args.cache,
        ignore_case=args.ignore_case,
        ignore_accents=args.ignore_accents,
    )
    try:
        if args.command == "stamp":
            stamped, results = stamp_file(args.claims, options)
        else:
            stamped, results = None, check_file(args.claims, options)
    except (OSError, ValueError) as exc:
        print(f"sourcecheck: {exc}", file=sys.stderr)
        return EXIT_USAGE

    counts = _summary(results)
    if args.json:
        out = {"summary": counts, "results": [r.to_dict() for r in results]}
        if stamped is not None:
            out["stamped"] = stamped
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        s = _style(sys.stdout, args.no_color)
        width = max((len(r.id) for r in results), default=0)
        for r in results:
            _print_result(r, s, width)
        checked = counts["pass"] + counts["fail"]
        line = f"{counts['pass']} of {checked} passed"
        if counts["skip"]:
            line += f"{s.sep}{counts['skip']} without a quote"
        if stamped is not None:
            line += f"{s.sep}{stamped} stamped"
        print(s.green(line) if not counts["fail"] else s.red(line))
    return EXIT_FAILED if counts["fail"] else EXIT_OK
