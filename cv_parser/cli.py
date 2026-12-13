"""Command-line interface. With no arguments it starts the interactive menu."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from cv_parser import __version__
from cv_parser import formatters as fmt
from cv_parser.extractors import SUPPORTED_FORMATS, EXTENSION_FORMATS, ExtractionError, extract
from cv_parser.anonymizer import anonymize_result, anonymize_text, link_values
from cv_parser.matcher import match_job
from cv_parser.models import CVResult
from cv_parser.normalizer import normalize
from cv_parser.parser import parse_document
from cv_parser.patterns import PATTERNS

OUTPUT_FORMATS = ("table", "json", "csv")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cv_parser",
        description="Extract author information from CVs (PDF, DOCX, HTML, TXT) using regular expressions. "
                    "Run without arguments for the interactive menu.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    fields_help = "comma-separated fields to keep, e.g. name,email,phone,skills"

    p_parse = sub.add_parser("parse", help="extract the author's information from one CV")
    p_parse.add_argument("file", help="path to a .pdf, .docx, .html or .txt CV")
    p_parse.add_argument("--format", "-f", choices=OUTPUT_FORMATS,
                         help="output format (default: table, or taken from the --output extension)")
    p_parse.add_argument("--output", "-o", help="write the result to this file")
    p_parse.add_argument("--fields", help=fields_help)
    p_parse.add_argument("--sections", action="store_true", help="JSON only: include each section's text")
    p_parse.add_argument("--highlight", action="store_true",
                         help="table only: also print the CV text with every regex match coloured")
    p_parse.add_argument("--match", metavar="JOB", help="compare with a job description (file, or the text itself)")
    p_parse.add_argument("--anonymize", action="store_true", help="hide name, email, phone, address, links...")

    p_batch = sub.add_parser("batch", help="parse every CV in a folder")
    p_batch.add_argument("folder", help="folder containing CVs")
    p_batch.add_argument("--format", "-f", choices=OUTPUT_FORMATS,
                         help="output format (default: table, or taken from the --output extension)")
    p_batch.add_argument("--output", "-o", help="write the results to this file")
    p_batch.add_argument("--fields", help=fields_help)
    p_batch.add_argument("--recursive", "-r", action="store_true", help="also look in sub-folders")
    p_batch.add_argument("--match", metavar="JOB", help="rank the CVs against a job description (file or text)")
    p_batch.add_argument("--anonymize", action="store_true", help="hide name, email, phone, address, links...")

    p_extract = sub.add_parser("extract", help="show the text extracted from a CV file")
    p_extract.add_argument("file", help="path to a .pdf, .docx, .html or .txt CV")
    p_extract.add_argument("--raw", action="store_true", help="show the text before normalisation")
    p_extract.add_argument("--anonymize", action="store_true",
                           help="replace personal data with placeholders (to share the CV)")

    p_regex = sub.add_parser("regex", help="list the regexes, or try one on a text or file")
    p_regex.add_argument("name", nargs="?", help="regex name, e.g. EMAIL (omit to list all)")
    p_regex.add_argument("text", nargs="?", help="text to search (omit when using --file)")
    p_regex.add_argument("--file", help="search the text of this CV file instead")
    p_regex.add_argument("--pattern", action="store_true", help="also print the regex source")

    p_web = sub.add_parser("web", help="start the web interface (needs Flask)")
    p_web.add_argument("--host", default="127.0.0.1", help="address to listen on (default 127.0.0.1)")
    p_web.add_argument("--port", type=int, default=5000, help="port (default 5000)")

    sub.add_parser("menu", help="start the interactive menu (same as no arguments)")
    return parser


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    args = build_parser().parse_args(argv)
    commands = {"parse": _cmd_parse, "batch": _cmd_batch, "extract": _cmd_extract,
                "regex": _cmd_regex, "web": _cmd_web}
    if args.command in commands:
        return commands[args.command](args)

    from cv_parser.menu import run_menu
    return run_menu()


# =========================================================================== parse / batch

def _cmd_parse(args: argparse.Namespace) -> int:
    out_format = args.format or _format_from_extension(args.output)
    if args.highlight and (out_format != "table" or args.output):
        return _error("--highlight works only with the table output on the screen.")
    try:
        fields = fmt.resolve_fields(args.fields)
        job_text = read_job(args.match) if args.match else None
        doc = extract(args.file)
    except (ExtractionError, ValueError) as exc:
        return _error(exc)

    result = parse_document(doc)
    if job_text is not None:
        result.job_match = match_job(result, job_text).to_dict()
    data = result.to_dict(include_sections=args.sections)
    if args.anonymize:
        data = anonymize_result(data)
    data = fmt.select_fields(data, fields)

    if args.highlight:
        text = normalize(doc.text)
        fmt.print_highlighted(anonymize_text(text, result.name, link_values(result.links))
                              if args.anonymize else text)
    if out_format == "json":
        _emit(fmt.to_json(data), args.output)
    elif out_format == "csv":
        _emit(fmt.to_csv([data]), args.output, csv=True)
    elif args.output:
        _emit(fmt.to_text(data), args.output)
    else:
        fmt.print_table(data)
        return 0
    if not args.output:
        for warning in result.warnings:
            print(f"Warning: {warning}", file=sys.stderr)
    return 0


def find_cv_files(folder: Path, recursive: bool = False) -> list[Path]:
    extensions = set(EXTENSION_FORMATS)
    candidates = folder.rglob("*") if recursive else folder.glob("*")
    return sorted(p for p in candidates if p.is_file() and p.suffix.lower() in extensions)


def parse_one(path: Path, job_text: str | None = None) -> CVResult:
    result = parse_document(extract(path))
    if job_text is not None:
        result.job_match = match_job(result, job_text).to_dict()
    return result


def parse_folder(folder: Path, recursive: bool = False, job_text: str | None = None,
                 anonymize: bool = False) -> list[dict]:
    """Parse every CV in `folder`; a file that cannot be read becomes a row with a warning."""
    rows = []
    for path in find_cv_files(folder, recursive):
        try:
            data = parse_one(path, job_text).to_dict()
            rows.append(anonymize_result(data) if anonymize else data)
        except ExtractionError as exc:
            rows.append({"source": str(path), "format": path.suffix.lstrip(".").lower(), "name": None,
                         "warnings": [f"Error: {exc}"]})
    return rows


def _cmd_batch(args: argparse.Namespace) -> int:
    folder = Path(args.folder)
    if not folder.is_dir():
        return _error(f"Not a folder: {folder}")
    try:
        fields = fmt.resolve_fields(args.fields)
        job_text = read_job(args.match) if args.match else None
    except (ExtractionError, ValueError) as exc:
        return _error(exc)

    rows = [fmt.select_fields(r, fields)
            for r in parse_folder(folder, args.recursive, job_text, args.anonymize)]
    if not rows:
        return _error(f"No CV files ({', '.join(SUPPORTED_FORMATS)}) found in {folder}")

    out_format = args.format or _format_from_extension(args.output)
    if out_format == "json":
        _emit(fmt.to_json(rows), args.output)
    elif out_format == "csv":
        _emit(fmt.to_csv(rows), args.output, csv=True)
    elif args.output:
        _emit("\n\n".join(fmt.to_text(r) for r in rows), args.output)
    else:
        fmt.print_batch_table(rows)
    return 0


def read_job(spec: str) -> str:
    """A job description given as a file path (any supported format) or as the text itself."""
    path = Path(spec)
    if path.is_file():
        return extract(path).text
    if path.suffix.lower() in EXTENSION_FORMATS or "/" in spec or "\\" in spec:
        raise ExtractionError(f"Job description file not found: {spec}")
    return spec


def _format_from_extension(output: str | None) -> str:
    suffix = Path(output).suffix.lower() if output else ""
    return {".json": "json", ".csv": "csv"}.get(suffix, "table")


def _emit(text: str, output: str | None, *, csv: bool = False) -> None:
    if output:
        # utf-8-sig for CSV so Excel shows ș, ț, ă correctly.
        Path(output).write_text(text if text.endswith("\n") else text + "\n",
                                encoding="utf-8-sig" if csv else "utf-8")
        print(f"Saved {output}")
    else:
        print(text, end="" if text.endswith("\n") else "\n")


# =========================================================================== extract / regex / web

def _cmd_extract(args: argparse.Namespace) -> int:
    try:
        doc = extract(args.file)
    except ExtractionError as exc:
        return _error(exc)

    text = doc.text if args.raw else normalize(doc.text)
    shown_name = doc.path.name
    if args.anonymize:
        parsed = parse_document(doc)
        text = anonymize_text(normalize(doc.text), parsed.name, link_values(parsed.links) + doc.links)
        shown_name = "[FILE]" + doc.path.suffix                  # file names often hold the name
    print(f"# {shown_name}  [{doc.format.upper()}, {len(text)} characters"
          f"{', raw' if args.raw else ''}]")
    for warning in doc.warnings:
        print(f"# WARNING: {warning}")
    if doc.links and not args.anonymize:      # links are personal data too
        print("# Links: " + ", ".join(doc.links))
    print()
    print(text)
    return 0


def list_regexes() -> str:
    width = max(map(len, PATTERNS))
    lines = [f"{len(PATTERNS)} regular expressions:", ""]
    for spec in PATTERNS.values():
        lines.append(f"  {spec.name:<{width}}  {spec.description}")
        lines.append(f"  {'':<{width}}  e.g. " + "  ·  ".join(spec.examples))
    return "\n".join(lines)


def try_regex(name: str, text: str, show_pattern: bool = False) -> str:
    """Run one regex on `text` and describe the matches. Raises KeyError for an unknown name."""
    spec = PATTERNS[name.upper()]
    text = normalize(text)
    lines = [f"{spec.name}: {spec.description}"]
    if show_pattern:
        lines.append(spec.regex.pattern)
    if spec.name == "SKILLS_SPLIT":
        items = [item for item in spec.regex.split(text) if item]
        lines.append(f"{len(items)} item(s): " + " | ".join(items))
        return "\n".join(lines)
    matches = list(spec.regex.finditer(text))
    lines.append(f"{len(matches)} match(es)")
    for m in matches:
        groups = {k: v for k, v in m.groupdict().items() if v is not None}
        extra = "  " + ", ".join(f"{k}={v!r}" for k, v in groups.items()) if groups else ""
        lines.append(f"  {m.group(0).strip()!r}{extra}")
    return "\n".join(lines)


def _cmd_regex(args: argparse.Namespace) -> int:
    if not args.name:
        print(list_regexes())
        print('\nTry one: python -m cv_parser regex EMAIL "write to a@example.com"')
        return 0
    if args.name.upper() not in PATTERNS:
        return _error(f"unknown regex '{args.name}'. Known: {', '.join(PATTERNS)}")

    if args.file:
        try:
            text = extract(args.file).text
        except ExtractionError as exc:
            return _error(exc)
    elif args.text is not None:
        text = args.text
    else:
        return _error("give a text to search, or --file <cv>.")
    print(try_regex(args.name, text, args.pattern))
    return 0


def _cmd_web(args: argparse.Namespace) -> int:
    root = Path(__file__).resolve().parent.parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from web.app import create_app
    except ImportError as exc:
        return _error(f"the web interface needs Flask ({exc}). Install it with: pip install flask")
    print(f"CV Parser web interface: http://{args.host}:{args.port}  (Ctrl+C to stop)")
    create_app().run(host=args.host, port=args.port, debug=False)
    return 0


# =========================================================================== helpers

def _error(message) -> int:
    print(f"Error: {message}", file=sys.stderr)
    return 1


def _utf8_console() -> None:
    """Windows consoles default to a legacy code page; make ș, ț, – etc. printable."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower() != "utf-8":
            stream.reconfigure(encoding="utf-8", errors="replace")
