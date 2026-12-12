"""Command-line interface. Full parsing commands and the interactive menu arrive in Phase 4."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from cv_parser import __version__
from cv_parser.extractors import ExtractionError, extract
from cv_parser.normalizer import normalize
from cv_parser.parser import parse_file
from cv_parser.patterns import PATTERNS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cv_parser",
        description="Extract author information from CVs (PDF, DOCX, HTML, TXT) using regular expressions.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_parse = sub.add_parser("parse", help="extract the author's information from a CV (JSON output)")
    p_parse.add_argument("file", help="path to a .pdf, .docx, .html or .txt CV")
    p_parse.add_argument("--output", "-o", help="write the JSON to this file instead of the screen")
    p_parse.add_argument("--sections", action="store_true", help="include the raw text of each section")

    p_extract = sub.add_parser("extract", help="show the text extracted from a CV file")
    p_extract.add_argument("file", help="path to a .pdf, .docx, .html or .txt CV")
    p_extract.add_argument("--raw", action="store_true", help="show the text before normalisation")

    p_regex = sub.add_parser("regex", help="list the regexes, or try one on a text or file")
    p_regex.add_argument("name", nargs="?", help="regex name, e.g. EMAIL (omit to list all)")
    p_regex.add_argument("text", nargs="?", help="text to search (omit when using --file)")
    p_regex.add_argument("--file", help="search the text of this CV file instead")
    p_regex.add_argument("--pattern", action="store_true", help="also print the regex source")
    return parser


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    args = build_parser().parse_args(argv)

    if args.command == "parse":
        return _cmd_parse(args)
    if args.command == "extract":
        return _cmd_extract(args)
    if args.command == "regex":
        return _cmd_regex(args)

    print("CV_Parser: the interactive menu arrives in Phase 4. For now try:\n"
          "  python -m cv_parser parse <file>\n"
          "  python -m cv_parser extract <file>\n"
          "  python -m cv_parser regex\n"
          "  python -m cv_parser regex PHONE \"Tel: 0745.123.456\"")
    return 0


def _cmd_parse(args: argparse.Namespace) -> int:
    try:
        result = parse_file(args.file)
    except ExtractionError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    data = json.dumps(result.to_dict(include_sections=args.sections), ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(data + "\n", encoding="utf-8")
        print(f"Saved {args.output}")
    else:
        print(data)
    for warning in result.warnings:
        print(f"Warning: {warning}", file=sys.stderr)
    return 0


def _cmd_regex(args: argparse.Namespace) -> int:
    if not args.name:
        width = max(map(len, PATTERNS))
        print(f"{len(PATTERNS)} regular expressions:\n")
        for spec in PATTERNS.values():
            print(f"  {spec.name:<{width}}  {spec.description}")
            print(f"  {'':<{width}}  e.g. " + "  ·  ".join(spec.examples))
        print("\nTry one: python -m cv_parser regex EMAIL \"write to a@example.com\"")
        return 0

    spec = PATTERNS.get(args.name.upper())
    if spec is None:
        print(f"Error: unknown regex '{args.name}'. Known: {', '.join(PATTERNS)}", file=sys.stderr)
        return 1

    if args.file:
        try:
            text = normalize(extract(args.file).text)
        except ExtractionError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
    elif args.text is not None:
        text = normalize(args.text)
    else:
        print("Error: give a text to search, or --file <cv>.", file=sys.stderr)
        return 1

    print(f"{spec.name}: {spec.description}")
    if args.pattern:
        print(spec.regex.pattern)

    if spec.name == "SKILLS_SPLIT":
        items = [item for item in spec.regex.split(text) if item]
        print(f"{len(items)} item(s): " + " | ".join(items))
        return 0

    matches = list(spec.regex.finditer(text))
    print(f"{len(matches)} match(es)")
    for m in matches:
        groups = {k: v for k, v in m.groupdict().items() if v is not None}
        extra = "  " + ", ".join(f"{k}={v!r}" for k, v in groups.items()) if groups else ""
        print(f"  {m.group(0).strip()!r}{extra}")
    return 0


def _cmd_extract(args: argparse.Namespace) -> int:
    try:
        doc = extract(args.file)
    except ExtractionError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    text = doc.text if args.raw else normalize(doc.text)
    print(f"# {doc.path.name}  [{doc.format.upper()}, {len(text)} characters"
          f"{', raw' if args.raw else ''}]")
    for warning in doc.warnings:
        print(f"# WARNING: {warning}")
    if doc.links:
        print("# Links: " + ", ".join(doc.links))
    print()
    print(text)
    return 0


def _utf8_console() -> None:
    """Windows consoles default to a legacy code page; make ș, ț, – etc. printable."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower() != "utf-8":
            stream.reconfigure(encoding="utf-8", errors="replace")
