"""File to raw text extraction for PDF, DOCX, HTML and TXT.

`extract(path)` detects the real format from the file's first bytes (falling back to
the extension), pulls out the text in reading order, collects hyperlinks
(mailto:, tel:, http...) and returns an `ExtractedDocument`. The text it returns is
*raw*: run it through `cv_parser.normalizer.normalize()` before applying regexes.
"""

from __future__ import annotations

import logging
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
            pages.append(page.extract_text() or "")
            links.extend(h.get("uri") for h in page.hyperlinks if h.get("uri"))
    return "\n\n".join(pages), links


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
