"""Command-line interface and interactive menu (implemented in Phase 4)."""

from __future__ import annotations

import argparse

from cv_parser import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cv_parser",
        description="Extract author information from CVs (PDF, DOCX, HTML, TXT) using regular expressions.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    build_parser().parse_args(argv)
    print("CV_Parser skeleton is installed. Parsing commands arrive in Phase 4.")
    return 0
