"""Command-line interface: deduplicate a stream of news items.

Input is JSONL by default -- one JSON object per line, with the
headline in ``title``/``text`` and any other fields (``time``,
``source``, ``url``, ...) passed through untouched.  RSS 2.0 and
Atom feeds and CSV files are also accepted (``--input-format``,
auto-detected by default).  Surviving items are written as JSONL
(or CSV with ``--output-format csv``), optionally with an
added ``time_local`` field holding the item's timestamp converted to
the requested timezone.

Examples::

    flashdedup examples/sample.jsonl
    flashdedup --threshold 0.85 --include 芯片 --exclude 广告 feed.jsonl -o out.jsonl
    cat feed.jsonl | flashdedup --stats > deduped.jsonl
    flashdedup --stats examples/sample.rss
    flashdedup --stats examples/sample.csv -o deduped.csv
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any, TextIO

from . import __version__
from .core import DEFAULT_TEXT_FIELDS, DEFAULT_THRESHOLD, deduplicate_with_report
from .csvio import dump_csv, parse_csv
from .feeds import parse_feed
from .timeutil import DEFAULT_TIMEZONE, convert_timestamp

__all__ = ["build_parser", "main"]


def _threshold(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}") from None
    if not 0.0 <= number <= 1.0:
        raise argparse.ArgumentTypeError(
            f"threshold must be between 0 and 1, got {number}"
        )
    return number


def _keyword_list(values: list[str] | None) -> list[str]:
    """Flatten repeated flags and comma-separated values into one list."""
    keywords: list[str] = []
    for value in values or []:
        keywords.extend(part.strip() for part in value.split(",") if part.strip())
    return keywords


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser (kept separate so ``--help`` is testable)."""
    parser = argparse.ArgumentParser(
        prog="flashdedup",
        description=(
            "Deduplicate financial news flashes / RSS-style items from a "
            "JSONL stream: exact duplicates after text normalisation and "
            "near duplicates by token-shingle Jaccard similarity."
        ),
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="input file (JSONL, RSS, Atom or CSV), or '-' / omitted to read stdin",
    )
    parser.add_argument(
        "--input-format",
        choices=("auto", "jsonl", "rss", "atom", "csv"),
        default="auto",
        help="input format (default: auto-detect; XML input is parsed "
        "as an RSS/Atom feed, a .csv file as CSV, anything else "
        "as JSONL)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="-",
        help="output file, or '-' / omitted to write stdout",
    )
    parser.add_argument(
        "--output-format",
        choices=("auto", "jsonl", "csv"),
        default="auto",
        help="output format (default: auto; CSV when the output file "
        "name ends in .csv, JSONL otherwise)",
    )
    parser.add_argument(
        "--threshold",
        type=_threshold,
        default=DEFAULT_THRESHOLD,
        metavar="FLOAT",
        help=(
            "near-duplicate similarity threshold between 0 and 1 "
            f"(default: {DEFAULT_THRESHOLD}); 1.0 removes exact duplicates only"
        ),
    )
    parser.add_argument(
        "--include",
        action="append",
        metavar="KEYWORD",
        help="keep only items containing this keyword; repeatable, "
        "comma-separated values allowed",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        metavar="KEYWORD",
        help="drop items containing this keyword; repeatable, "
        "comma-separated values allowed",
    )
    parser.add_argument(
        "--field",
        action="append",
        dest="fields",
        metavar="NAME",
        help="text field to compare (default: title and text); repeatable",
    )
    parser.add_argument(
        "--keep",
        choices=("first", "last"),
        default="first",
        help="which occurrence of a duplicated story to keep (default: first)",
    )
    parser.add_argument(
        "--timezone",
        default=DEFAULT_TIMEZONE,
        metavar="ZONE",
        help=f"timezone for the added time_local field (default: {DEFAULT_TIMEZONE})",
    )
    parser.add_argument(
        "--time-field",
        default="time",
        metavar="NAME",
        help="field holding the item timestamp (default: time)",
    )
    parser.add_argument(
        "--no-time-conversion",
        action="store_true",
        help="do not add a converted time_local field to the output",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="print kept/duplicate/filtered counts to stderr",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    return parser


def _read_items(
    text: str, source_name: str, input_format: str = "auto"
) -> list[dict[str, Any]]:
    if input_format in ("rss", "atom") or (
        input_format == "auto" and text.lstrip().startswith("<")
    ):
        try:
            return parse_feed(text)
        except ValueError as exc:
            raise ValueError(f"{source_name}: {exc}") from exc
    if input_format == "csv" or (
        input_format == "auto" and source_name.lower().endswith(".csv")
    ):
        try:
            return parse_csv(text)
        except ValueError as exc:
            raise ValueError(f"{source_name}: {exc}") from exc
    items: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"{source_name}:{line_number}: invalid JSON: {exc.msg}"
            ) from exc
        if not isinstance(parsed, dict):
            raise ValueError(
                f"{source_name}:{line_number}: expected a JSON object per line, "
                f"got {type(parsed).__name__}"
            )
        items.append(parsed)
    return items


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = build_parser().parse_args(argv)

    try:
        if args.input == "-":
            items = _read_items(sys.stdin.read(), "<stdin>", args.input_format)
        else:
            with open(args.input, encoding="utf-8") as handle:
                items = _read_items(handle.read(), args.input, args.input_format)
    except OSError as exc:
        print(f"flashdedup: cannot read input: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"flashdedup: {exc}", file=sys.stderr)
        return 2

    report = deduplicate_with_report(
        items,
        threshold=args.threshold,
        include_keywords=_keyword_list(args.include),
        exclude_keywords=_keyword_list(args.exclude),
        fields=tuple(args.fields) if args.fields else DEFAULT_TEXT_FIELDS,
        keep=args.keep,
    )

    output_items: list[dict[str, Any]] = []
    for item in report.kept:
        result = dict(item)
        if not args.no_time_conversion and args.time_field in result:
            try:
                converted = convert_timestamp(result[args.time_field], args.timezone)
            except ValueError as exc:
                print(f"flashdedup: {exc}", file=sys.stderr)
                return 2
            if converted is not None:
                result["time_local"] = converted
        output_items.append(result)

    output_format = args.output_format
    if output_format == "auto":
        output_format = (
            "csv" if args.output.lower().endswith(".csv") else "jsonl"
        )
    try:
        if args.output == "-":
            _write_items(sys.stdout, output_items, output_format)
        else:
            with open(args.output, "w", encoding="utf-8", newline="") as handle:
                _write_items(handle, output_items, output_format)
    except OSError as exc:
        print(f"flashdedup: cannot write output: {exc}", file=sys.stderr)
        return 2

    if args.stats:
        print(
            f"flashdedup: {report.total} in, {len(report.kept)} kept, "
            f"{len(report.duplicates)} duplicates dropped, "
            f"{len(report.filtered)} filtered out",
            file=sys.stderr,
        )
    return 0


def _write_items(
    stream: TextIO, items: list[dict[str, Any]], output_format: str = "jsonl"
) -> None:
    if output_format == "csv":
        stream.write(dump_csv(items))
        return
    for item in items:
        stream.write(json.dumps(item, ensure_ascii=False) + "\n")


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
