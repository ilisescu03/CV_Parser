"""File to raw text extraction for PDF, DOCX, HTML and TXT.

`extract(path)` detects the real format from the file's first bytes (falling back to
the extension), pulls out the text in reading order, collects hyperlinks
(mailto:, tel:, http...) and returns an `ExtractedDocument`. The text it returns is
*raw*: run it through `cv_parser.normalizer.normalize()` before applying regexes.
"""

from __future__ import annotations

import logging
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

SUPPORTED_FORMATS = ("pdf", "docx", "html", "txt")
EXTENSION_FORMATS = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".html": "html",
    ".htm": "html",
    ".xhtml": "html",
    ".txt": "txt",
    ".text": "txt",
    ".md": "txt",
}
# Formats people commonly try that we cannot read, with a helpful hint.
KNOWN_UNSUPPORTED = {
    ".doc": "old Word 97-2003 format; save it as .docx or PDF first",
    ".odt": "OpenDocument format; save it as .docx or PDF first",
    ".rtf": "RTF format; save it as .docx or PDF first",
    ".png": "image; scanned CVs need OCR, which is not supported",
    ".jpg": "image; scanned CVs need OCR, which is not supported",
    ".jpeg": "image; scanned CVs need OCR, which is not supported",
}

# Minimum number of non-space characters for a PDF to count as having a text layer.
MIN_PDF_TEXT_CHARS = 20


class ExtractionError(Exception):
    """The file exists but could not be read (corrupt, encrypted, wrong format...)."""


class UnsupportedFormatError(ExtractionError):
    """The file is in a format the parser does not handle."""


@dataclass
class ExtractedDocument:
    path: Path
    format: str
    text: str
    links: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not self.text.strip()


# --------------------------------------------------------------------------- public API

def extract(path: str | Path) -> ExtractedDocument:
    """Read a CV file and return its raw text, links and any warnings."""
    path = Path(path)
    if not path.exists():
        raise ExtractionError(f"File not found: {path}")
    if not path.is_file():
        raise ExtractionError(f"Not a file: {path}")

    fmt = detect_format(path)
    reader = _READERS[fmt]
    try:
        doc = reader(path)
    except ExtractionError:
        raise
    except Exception as exc:  # library-specific errors for corrupt files
        raise ExtractionError(f"Could not read {path.name} as {fmt.upper()}: {exc}") from exc

    ext_fmt = EXTENSION_FORMATS.get(path.suffix.lower())
    if ext_fmt and ext_fmt != fmt:
        doc.warnings.append(
            f"File extension is '{path.suffix}' but the content is {fmt.upper()}; read it as {fmt.upper()}."
        )
    doc.links = _dedupe(doc.links)
    return doc


def detect_format(path: Path) -> str:
    """Detect the format from magic bytes first, then from the extension."""
    with path.open("rb") as fh:
        head = fh.read(2048)

    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        if _is_docx(path):
            return "docx"
        raise UnsupportedFormatError(
            f"{path.name} is a ZIP-based file but not a Word .docx document."
        )
    if head.startswith(b"\xd0\xcf\x11\xe0"):  # OLE2 container: .doc, .xls...
        raise UnsupportedFormatError(
            f"{path.name} is an old Office 97-2003 file; save it as .docx or PDF first."
        )

    suffix = path.suffix.lower()
    if suffix in KNOWN_UNSUPPORTED:
        raise UnsupportedFormatError(f"{path.name}: {KNOWN_UNSUPPORTED[suffix]}.")

    if _looks_binary(head):
        raise UnsupportedFormatError(
            f"{path.name} is a binary file in an unknown format. "
            f"Supported: {', '.join(SUPPORTED_FORMATS)}."
        )

    sniff = _decode(head).lstrip().lower()
    if sniff.startswith(("<!doctype html", "<html", "<?xml")) or "<html" in sniff[:500]:
        return "html"
    if suffix in EXTENSION_FORMATS:
        return EXTENSION_FORMATS[suffix]
    return "txt"  # any other readable text file


# --------------------------------------------------------------------------- PDF

def _read_pdf(path: Path) -> ExtractedDocument:
    doc = ExtractedDocument(path=path, format="pdf", text="")
    text = ""
    try:
        text, links = _read_pdf_pdfplumber(path)
        doc.links.extend(links)
    except Exception as exc:
        doc.warnings.append(f"pdfplumber failed ({exc.__class__.__name__}); tried pypdf instead.")

    if _visible_chars(text) < MIN_PDF_TEXT_CHARS:
        try:
            fallback = _read_pdf_pypdf(path)
        except Exception as exc:
            if not text:
                raise ExtractionError(f"Could not read PDF {path.name}: {exc}") from exc
            fallback = ""
        if _visible_chars(fallback) > _visible_chars(text):
            text = fallback

    if _visible_chars(text) < MIN_PDF_TEXT_CHARS:
        doc.warnings.append(
            "The PDF has no usable text layer; it is probably a scanned image. "
            "OCR is not supported, so no information can be extracted."
        )
    doc.text = text
    return doc


def _read_pdf_pdfplumber(path: Path) -> tuple[str, list[str]]:
    import pdfplumber

    # pdfminer logs noisy warnings for slightly malformed PDFs; keep the console clean.
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    pages, links = [], []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            pages.append(_page_text(page))
            links.extend(h.get("uri") for h in page.hyperlinks if h.get("uri"))
    return "\n\n".join(remove_repeated_margins(pages)), links


# ---- two-column (sidebar) layouts

LINE_TOLERANCE = 1.5        # points: words whose baselines differ less are on the same line
MIN_GUTTER_WIDTH = 8        # points of empty space between the two columns
SIDEBAR_MAX_ALIGNED = 0.4   # label layouts (Europass) align >50% of left lines with the right column


def _page_text(page) -> str:
    """Text of one page, reading a sidebar layout column by column instead of line by line."""
    words = page.extract_words()
    gutter = find_sidebar_gutter(words, page.width)
    if gutter is None:
        return page.extract_text() or ""
    return columns_text(words, gutter)


def _group_lines(words: list[dict]) -> list[list[dict]]:
    lines: list[list[dict]] = []
    for w in sorted(words, key=lambda w: (w["bottom"], w["x0"])):
        if lines and abs(lines[-1][0]["bottom"] - w["bottom"]) <= LINE_TOLERANCE:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def find_sidebar_gutter(words: list[dict], width: float) -> float | None:
    """x of the gap between a sidebar and the main column, or None for other layouts.

    A sidebar layout has (1) a vertical strip, at least MIN_GUTTER_WIDTH wide, that
    (almost) no word crosses, with text on both sides, and (2) left-hand lines that are
    NOT on the same baselines as the right-hand ones: the two columns flow independently.
    A "label | content" layout such as the classic Europass CV passes (1) but not (2),
    and there reading line by line is the right thing to do.
    """
    if len(words) < 20:
        return None
    max_crossing = max(1, len(words) // 100)

    def crossing(x: float) -> int:
        return sum(1 for w in words if w["x0"] - 1 < x < w["x1"] + 1)

    # Widest vertical strip that at most `max_crossing` words cross.
    runs: list[tuple[float, float]] = []
    run_start = None
    x = width * 0.15
    while x <= width * 0.7:
        if crossing(x) <= max_crossing:
            run_start = x if run_start is None else run_start
        elif run_start is not None:
            runs.append((run_start, x))
            run_start = None
        x += 1
    if run_start is not None:
        runs.append((run_start, x))
    # Try the empty strips from the widest down: the widest can be the margin right of a
    # main column with short lines, which has no text on its far side.
    for start, end in sorted(runs, key=lambda r: r[1] - r[0], reverse=True):
        if end - start < MIN_GUTTER_WIDTH:
            break
        gutter = _column_gap(words, start, end, crossing)
        if gutter is not None:
            return gutter
    return None


def _column_gap(words: list[dict], start: float, end: float, crossing) -> float | None:
    """The x inside the strip [start, end] that splits the page into a sidebar and a main
    column, or None when the strip does not do that."""
    # Inside the strip, the x crossed by the fewest words (ties: nearest the middle).
    middle = (start + end) / 2
    gutter = min((crossing(x), abs(x - middle), x) for x in _frange(start, end, 1))[2]
    left = [w for w in words if w["x1"] <= gutter]
    right = [w for w in words if w["x0"] >= gutter]
    if min(len(left), len(right)) < max(15, 0.05 * len(words)):   # sidebars are sparse
        return None
    left_lines = [line[0]["bottom"] for line in _group_lines(left)]
    right_lines = [line[0]["bottom"] for line in _group_lines(right)]
    if len(left_lines) < 4:
        return None
    aligned = sum(1 for b in left_lines if any(abs(b - r) <= LINE_TOLERANCE for r in right_lines))
    return gutter if aligned / len(left_lines) < SIDEBAR_MAX_ALIGNED else None


def columns_text(words: list[dict], gutter: float) -> str:
    """Read lines top to bottom; runs of lines that don't cross the gutter are read
    left column first, then right column. Lines crossing the gutter are full-width."""
    out: list[str] = []
    left: list[str] = []
    right: list[str] = []

    def flush() -> None:
        out.extend(left)
        out.extend(right)
        left.clear()
        right.clear()

    for line in _group_lines(words):
        if _is_full_width(line, gutter):
            flush()
            out.append(" ".join(w["text"] for w in line))
            continue
        # Each word goes to the column its centre is in.
        lpart = [w["text"] for w in line if (w["x0"] + w["x1"]) / 2 < gutter]
        rpart = [w["text"] for w in line if (w["x0"] + w["x1"]) / 2 >= gutter]
        if lpart:
            left.append(" ".join(lpart))
        if rpart:
            right.append(" ".join(rpart))
    flush()
    return "\n".join(out)


def _is_full_width(line: list[dict], gutter: float) -> bool:
    """A line belongs to both columns when a word spans the gutter well into both sides,
    or when the text runs across it without the column gap (a full-width paragraph)."""
    if any(w["x0"] < gutter - 10 and w["x1"] > gutter + 10 for w in line):
        return True
    left = [w for w in line if (w["x0"] + w["x1"]) / 2 < gutter]
    right = [w for w in line if (w["x0"] + w["x1"]) / 2 >= gutter]
    if not left or not right:
        return False
    # Text running across: the gap at the gutter is no wider than the line's own word spacing.
    gap = right[0]["x0"] - left[-1]["x1"]
    spacing = sorted(b["x0"] - a["x1"] for a, b in zip(line, line[1:]) if a is not left[-1])
    usual = spacing[len(spacing) // 2] if spacing else 3
    return gap <= max(4, 1.5 * usual)


def _frange(start: float, end: float, step: float):
    while start <= end:
        yield start
        start += step


# ---- repeated page headers / footers

_DIGITS = re.compile(r"\d+")
MARGIN_LINES = 3


def remove_repeated_margins(pages: list[str]) -> list[str]:
    """Drop page headers/footers repeated on most pages ("© Europass ... Page 2 / 3").

    A line counts as repeated when, with its numbers ignored, it is among the first or
    last MARGIN_LINES lines of at least half the pages (and of 2 or more). Footers are
    removed everywhere; a repeated header is kept on the first page, where it may hold
    the name.
    """
    if len(pages) < 2:
        return pages

    def key(line: str) -> str:
        return _DIGITS.sub("#", line.strip().lower())

    def margins(text: str) -> tuple[list[str], list[str]]:
        lines = [line for line in text.split("\n") if line.strip()]
        return lines[:MARGIN_LINES], lines[-MARGIN_LINES:]

    head_count: dict[str, int] = {}
    foot_count: dict[str, int] = {}
    for text in pages:
        head, foot = margins(text)
        for k in {key(line) for line in head}:
            head_count[k] = head_count.get(k, 0) + 1
        for k in {key(line) for line in foot}:
            foot_count[k] = foot_count.get(k, 0) + 1
    needed = max(2, (len(pages) + 1) // 2)
    headers = {k for k, n in head_count.items() if n >= needed}
    footers = {k for k, n in foot_count.items() if n >= needed}
    if not headers and not footers:
        return pages

    cleaned = []
    for i, text in enumerate(pages):
        head, foot = margins(text)
        drop_head = {key(line) for line in head} & headers if i > 0 else set()
        drop_foot = {key(line) for line in foot} & footers
        kept = []
        for line in text.split("\n"):
            k = key(line)
            if line.strip() and (k in drop_foot or k in drop_head):
                continue
            kept.append(line)
        cleaned.append("\n".join(kept))
    return cleaned


def _read_pdf_pypdf(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(path)
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ExtractionError(f"{path.name} is password-protected.") from exc
    return "\n\n".join(page.extract_text() or "" for page in reader.pages)


# --------------------------------------------------------------------------- DOCX

def _read_docx(path: Path) -> ExtractedDocument:
    import docx

    document = docx.Document(str(path))
    lines: list[str] = []

    # Headers often hold the contact block in CV templates.
    for section in document.sections:
        for part in (section.header, section.first_page_header):
            if part is not None and not part.is_linked_to_previous:
                _docx_blocks(part, lines)

    _docx_blocks(document, lines)

    links = [
        rel.target_ref
        for rel in document.part.rels.values()
        if rel.reltype.endswith("/hyperlink") and rel.is_external
    ]
    return ExtractedDocument(path=path, format="docx", text="\n".join(lines), links=links)


def _docx_blocks(container, lines: list[str]) -> None:
    """Append paragraphs and tables of `container` to `lines`, in document order."""
    from docx.table import Table

    for block in container.iter_inner_content():
        if isinstance(block, Table):
            _docx_table(block, lines)
        else:
            lines.append(block.text)


def _docx_table(table, lines: list[str]) -> None:
    """One line per row with cells joined by ' | '. Nested tables are flattened."""
    from docx.table import Table

    for row in table.rows:
        cells: list[str] = []
        seen_cells = set()
        for cell in row.cells:
            # Merged cells are returned once per grid column; keep only the first.
            if id(cell._tc) in seen_cells:
                continue
            seen_cells.add(id(cell._tc))

            parts: list[str] = []
            for block in cell.iter_inner_content():
                if isinstance(block, Table):
                    nested: list[str] = []
                    _docx_table(block, nested)
                    parts.extend(nested)
                elif block.text.strip():
                    parts.append(block.text.strip())
            if parts:
                cells.append(" ".join(parts))
        if cells:
            lines.append(" | ".join(cells))
    lines.append("")  # blank line after a table separates it from what follows


# --------------------------------------------------------------------------- HTML

# Elements that start a new line in the browser; their text must not run together.
_HTML_BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "dd", "details", "div", "dl", "dt",
    "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5",
    "h6", "header", "hr", "li", "main", "nav", "ol", "p", "pre", "section", "summary",
    "table", "tbody", "thead", "tfoot", "tr", "ul", "caption",
}
# Larger containers: a blank line around them marks a paragraph / entry boundary.
_HTML_PARAGRAPH_TAGS = {
    "article", "aside", "dl", "footer", "header", "main", "ol", "section", "table", "ul",
    "h1", "h2", "h3", "h4", "h5", "h6",
}
_HTML_DROP_TAGS = {"script", "style", "noscript", "template", "head", "svg", "iframe", "object"}
_PARAGRAPH_MARK = "\ue000"  # Unicode private-use char: not whitespace, never in real CV text


def _read_html(path: Path) -> ExtractedDocument:
    from bs4 import BeautifulSoup

    markup = _decode(path.read_bytes())
    soup = BeautifulSoup(markup, "html.parser")

    for tag in soup.find_all(_HTML_DROP_TAGS):
        tag.decompose()
    for tag in soup.find_all(style=True):
        style = tag["style"].replace(" ", "").lower()
        if "display:none" in style or "visibility:hidden" in style:
            tag.decompose()
    for tag in soup.find_all(hidden=True):
        tag.decompose()

    links = [a["href"].strip() for a in soup.find_all("a", href=True) if a["href"].strip()]
    links = [href for href in links if not href.startswith(("#", "javascript:"))]

    for br in soup.find_all("br"):
        br.replace_with("\n")
    for cell in soup.find_all(["td", "th"]):
        cell.insert_before(" | ")
    for tag in soup.find_all(_HTML_BLOCK_TAGS | _HTML_PARAGRAPH_TAGS):
        sep = f"\n{_PARAGRAPH_MARK}\n" if tag.name in _HTML_PARAGRAPH_TAGS else "\n"
        tag.insert_before(sep)
        tag.insert_after(sep)

    # Source-code line breaks inside the markup mean nothing; only block boundaries
    # (and <br>) produce lines. Empty lines are dropped, paragraph marks become one blank line.
    out: list[str] = []
    for line in soup.get_text().splitlines():
        # Rows start with " | " from the cell separator; drop that leading separator.
        line = line.strip().removeprefix("| ").strip()
        if line == _PARAGRAPH_MARK:
            if out and out[-1] != "":
                out.append("")
        elif line:
            out.append(line)
    return ExtractedDocument(path=path, format="html", text="\n".join(out).strip(), links=links)


# --------------------------------------------------------------------------- TXT

def _read_txt(path: Path) -> ExtractedDocument:
    return ExtractedDocument(path=path, format="txt", text=_decode(path.read_bytes()))


_READERS = {"pdf": _read_pdf, "docx": _read_docx, "html": _read_html, "txt": _read_txt}


# --------------------------------------------------------------------------- helpers

def _decode(data: bytes) -> str:
    """Decode text of unknown encoding: BOMs, then UTF-8, then Central European, then Latin-1."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        # A multi-byte character cut off at the end of a sniffed chunk is still UTF-8.
        if exc.start >= len(data) - 3 and exc.reason == "unexpected end of data":
            return data.decode("utf-8", errors="ignore")
    for encoding in ("cp1250", "latin-1"):  # cp1250 covers Romanian legacy files
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def _looks_binary(head: bytes) -> bool:
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return False  # UTF-16 text has NUL bytes but is still text
    return b"\x00" in head


def _is_docx(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            return "word/document.xml" in zf.namelist()
    except zipfile.BadZipFile:
        return False


def _visible_chars(text: str) -> int:
    return sum(1 for ch in text if not ch.isspace())


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))
