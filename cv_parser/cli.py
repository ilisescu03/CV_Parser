"""Command-line interface. Full parsing commands and the interactive menu arrive in Phase 4."""

from __future__ import annotations

import argparse
import sys

from cv_parser import __version__
from cv_parser.extractors import ExtractionError, extract
from cv_parser.normalizer import normalize


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cv_parser",
        description="Extract author information from CVs (PDF, DOCX, HTML, TXT) using regular expressions.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_extract = sub.add_parser("extract", help="show the text extracted from a CV file")
    p_extract.add_argument("file", help="path to a .pdf, .docx, .html or .txt CV")
    p_extract.add_argument("--raw", action="store_true", help="show the text before normalisation")
    return parser


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    args = build_parser().parse_args(argv)

    if args.command == "extract":
        return _cmd_extract(args)

    print("CV_Parser: parsing commands arrive in Phase 4. "
          "For now try: python -m cv_parser extract <file>")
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
