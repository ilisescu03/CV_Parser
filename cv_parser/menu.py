"""Interactive text menu (started by `python -m cv_parser` with no arguments)."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from cv_parser import formatters as fmt
from cv_parser.cli import find_cv_files, list_regexes, parse_folder, parse_one, read_job, try_regex
from cv_parser.extractors import ExtractionError, extract
from cv_parser.normalizer import normalize
from cv_parser.patterns import PATTERNS

MENU = """
===== CV Parser =====
1. Parse a CV file
2. Parse all CVs in a folder
3. Show one field of the last result
4. Export the last result (JSON / CSV)
5. Show the regex list / try a regex
6. Compare the last result with a job description
7. Show the last CV's text with highlighted regex matches
0. Exit"""


class _Quit(Exception):
    """Raised when input ends (Ctrl+Z / Ctrl+D) to leave the menu cleanly."""


def run_menu(input_fn: Callable[[str], str] = input, print_fn: Callable[..., None] = print) -> int:
    def ask(prompt: str) -> str:
        try:
            return input_fn(prompt).strip()
        except (EOFError, KeyboardInterrupt, OSError):
            raise _Quit from None

    def ask_path(prompt: str) -> Path:
        # Windows "Copy as path" wraps the path in quotes.
        return Path(ask(prompt).strip('"').strip("'"))

    last: list[dict] = []
    last_source: tuple[str, Path] | None = None     # ("file" | "folder", path): to re-run with a job
    try:
        while True:
            print_fn(MENU)
            choice = ask("Choose an option: ")
            if choice == "0":
                print_fn("Bye!")
                return 0
            elif choice == "1":
                path = ask_path("Path to the CV file: ")
                try:
                    last = [parse_one(path).to_dict()]
                except ExtractionError as exc:
                    print_fn(f"Error: {exc}")
                    continue
                last_source = ("file", path)
                fmt.print_table(last[0])
            elif choice == "2":
                folder = ask_path("Folder with CVs: ")
                if not folder.is_dir():
                    print_fn(f"Error: not a folder: {folder}")
                    continue
                if not find_cv_files(folder):
                    print_fn("No CV files found in that folder.")
                    continue
                last = parse_folder(folder)
                last_source = ("folder", folder)
                fmt.print_batch_table(last)
            elif choice == "3":
                if not last:
                    print_fn("Parse a CV first (option 1 or 2).")
                    continue
                _show_field(last, ask, print_fn)
            elif choice == "4":
                if not last:
                    print_fn("Parse a CV first (option 1 or 2).")
                    continue
                _export(last, ask, print_fn)
            elif choice == "5":
                _regex_menu(ask, print_fn)
            elif choice == "6":
                if last_source is None:
                    print_fn("Parse a CV first (option 1 or 2).")
                    continue
                spec = ask("Job description file, or paste the job text on one line: ").strip('"')
                try:
                    job_text = read_job(spec)
                    kind, path = last_source
                    if kind == "file":
                        last = [parse_one(path, job_text).to_dict()]
                        fmt.print_table(last[0])
                    else:
                        last = parse_folder(path, job_text=job_text)
                        fmt.print_batch_table(last)
                except ExtractionError as exc:
                    print_fn(f"Error: {exc}")
            elif choice == "7":
                if last_source is None or last_source[0] != "file":
                    print_fn("Parse a single CV first (option 1).")
                    continue
                fmt.print_highlighted(normalize(extract(last_source[1]).text))
            else:
                print_fn("Unknown option, type a number from the menu.")
    except _Quit:
        print_fn("\nBye!")
        return 0


def _show_field(results: list[dict], ask, print_fn) -> None:
    for i, name in enumerate(fmt.FIELDS, 1):
        print_fn(f"  {i:>2}. {name}")
    choice = ask("Field number or name: ")
    try:
        field = fmt.FIELDS[int(choice) - 1] if choice.isdigit() else (fmt.resolve_fields(choice) or [None])[0]
    except (IndexError, ValueError):
        field = None
    if field is None:
        print_fn("Unknown field.")
        return
    for data in results:
        label = data.get("name") or data.get("source")
        value = data.get(field)
        if isinstance(value, (list, dict)):
            print_fn(f"{label}:\n{fmt.to_json(value)}")
        else:
            print_fn(f"{label}: {value if value is not None else '(not found)'}")


def _export(results: list[dict], ask, print_fn) -> None:
    kind = ask("Format, json or csv [json]: ").lower() or "json"
    if kind not in ("json", "csv"):
        print_fn("Choose json or csv.")
        return
    default = f"result.{kind}" if len(results) == 1 else f"results.{kind}"
    target = Path(ask(f"File name [{default}]: ").strip('"') or default)
    if kind == "json":
        text = fmt.to_json(results[0] if len(results) == 1 else results)
        target.write_text(text + "\n", encoding="utf-8")
    else:
        target.write_text(fmt.to_csv(results), encoding="utf-8-sig")
    print_fn(f"Saved {target.resolve()}")


def _regex_menu(ask, print_fn) -> None:
    print_fn(list_regexes())
    while True:
        name = ask("\nRegex name to try (Enter to go back): ")
        if not name:
            return
        if name.upper() not in PATTERNS:
            print_fn("Unknown regex name.")
            continue
        text = ask("Text to search: ")
        print_fn(try_regex(name, text))
