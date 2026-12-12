"""Tests for cv_parser.extractors on the sample CVs and on broken / unusual files."""

import shutil
from pathlib import Path

import pytest

from cv_parser.cli import main
from cv_parser.extractors import (
    ExtractionError,
    UnsupportedFormatError,
    detect_format,
    extract,
)
from cv_parser.normalizer import normalize

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def text_of(name: str) -> str:
    return normalize(extract(SAMPLES / name).text)


# --------------------------------------------------------------------------- each sample

@pytest.mark.parametrize(
    ("name", "fmt", "must_contain"),
    [
        ("cv_en.pdf", "pdf", ["John A. Carter", "john.carter+jobs@example.com", "WORK EXPERIENCE",
                              "Jan 2022 – Present", "GPA: 3.8/4.0", "C#", ".NET"]),
        ("cv_ro.pdf", "pdf", ["Ana-Maria POPESCU", "0745.123.456", "Data nașterii: 05.07.2001",
                              "Experiență profesională", "mar. 2023 – Prezent", "Media: 9,45"]),
        ("cv_tables.docx", "docx", ["Curriculum Vitae", "Mihai-Ionuț Dumitrescu",
                                    "(0230) 524 801 / 0040 722 000 111", "Work Experience",
                                    "2021-03 — now | Data Engineer | Fabrikam Data SRL",
                                    "English | C1/C2"]),
        ("cv_europass.html", "html", ["Elena Ionescu", "elena.ionescu@example.org", "+40 264 555 019",
                                      "Experiența profesională", "01.2020 – în prezent",
                                      "Engleză | C2"]),
        ("cv_messy.txt", "txt", ["RADU Andrei-Cosmin", "radu.andrei [at] example [dot] com",
                                 "Full-stack developer @ Tailspin Toys", "configuration", "workflow",
                                 "Universitatea Ștefan cel Mare"]),
    ],
)
def test_samples_extract_expected_text(name, fmt, must_contain):
    doc = extract(SAMPLES / name)
    assert doc.format == fmt
    assert not doc.is_empty
    text = normalize(doc.text)
    for snippet in must_contain:
        assert snippet in text, f"{snippet!r} missing from {name}"


def test_no_artefacts_left_after_normalisation():
    for name in ("cv_en.pdf", "cv_ro.pdf", "cv_tables.docx", "cv_europass.html", "cv_messy.txt"):
        text = text_of(name)
        for bad in (" ", "​", "ﬁ", "ﬂ", "ş", "ţ", "\r", "\t"):
            assert bad not in text, f"{bad!r} left in {name}"


def test_scanned_pdf_warns_instead_of_failing():
    doc = extract(SAMPLES / "cv_scanned.pdf")
    assert doc.is_empty
    assert any("scanned" in w for w in doc.warnings)


def test_docx_keeps_document_order_with_tables():
    lines = text_of("cv_tables.docx").split("\n")
    order = ["Curriculum Vitae", "Name | Mihai-Ionuț Dumitrescu", "1. Work Experience",
             "2021-03 — now | Data Engineer | Fabrikam Data SRL", "2. Education", "4. Languages"]
    positions = [lines.index(item) for item in order]
    assert positions == sorted(positions)


def test_html_drops_scripts_and_collects_links():
    doc = extract(SAMPLES / "cv_europass.html")
    assert "tracker.example.com" not in doc.text  # email hidden in a <script>
    assert "font-family" not in doc.text          # <style> content
    assert "mailto:elena.ionescu@example.org" in doc.links
    assert "tel:+40-264-555-019" in doc.links
    assert "https://github.com/elena-ux" in doc.links


def test_html_inline_elements_stay_on_one_line():
    text = text_of("cv_europass.html")
    # <a> inside <li> must not split "E-mail:" from the address.
    assert "E-mail: elena.ionescu@example.org" in text.split("\n")
    # Table cells joined on one line, no leading separator.
    assert "Germană | B1" in text.split("\n")


def test_html_blank_lines_only_between_blocks():
    text = text_of("cv_europass.html")
    assert "\n\n\n" not in text
    assert "Elena Ionescu\n\nE-mail:" in text            # header h1 -> contact list
    assert "Telefon: +40 264 555 019\nLinkedIn:" in text  # list items stay together


# --------------------------------------------------------------------------- format detection

def test_renamed_file_detected_by_content(tmp_path):
    fake = tmp_path / "cv.txt"
    shutil.copy(SAMPLES / "cv_en.pdf", fake)
    doc = extract(fake)
    assert doc.format == "pdf"
    assert "John A. Carter" in doc.text
    assert any("extension" in w for w in doc.warnings)


def test_html_without_extension(tmp_path):
    f = tmp_path / "profile"
    f.write_text("<!DOCTYPE html><html><body><p>Jane Doe</p></body></html>", encoding="utf-8")
    assert detect_format(f) == "html"


def test_unknown_text_extension_read_as_txt(tmp_path):
    f = tmp_path / "cv.cv"
    f.write_text("Jane Doe\njane@example.com", encoding="utf-8")
    assert extract(f).format == "txt"


@pytest.mark.parametrize(
    ("content", "encoding"),
    [("Ștefan Țurcanu", "utf-8"), ("Ștefan Țurcanu", "utf-8-sig"), ("Ștefan Țurcanu", "utf-16"),
     ("Ştefan Ţurcanu", "cp1250")],
)
def test_txt_encodings(tmp_path, content, encoding):
    f = tmp_path / "cv.txt"
    f.write_bytes(content.encode(encoding))
    assert normalize(extract(f).text) == "Ștefan Țurcanu"


# --------------------------------------------------------------------------- errors

def test_missing_file():
    with pytest.raises(ExtractionError, match="not found"):
        extract(SAMPLES / "does_not_exist.pdf")


def test_directory_is_rejected():
    with pytest.raises(ExtractionError, match="Not a file"):
        extract(SAMPLES)


@pytest.mark.parametrize(
    ("filename", "data", "match"),
    [
        ("cv.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100, "Office 97-2003"),
        ("cv.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 100, "OCR"),
        ("cv.zip", b"PK\x03\x04" + b"\x00" * 100, "not a Word"),
        ("cv.bin", b"\x00\x01\x02\x03" * 50, "binary"),
    ],
)
def test_unsupported_formats(tmp_path, filename, data, match):
    f = tmp_path / filename
    f.write_bytes(data)
    with pytest.raises(UnsupportedFormatError, match=match):
        extract(f)


def test_corrupt_pdf(tmp_path):
    f = tmp_path / "broken.pdf"
    f.write_bytes(b"%PDF-1.7\nthis is not really a pdf\n%%EOF")
    with pytest.raises(ExtractionError):
        extract(f)


def test_corrupt_docx(tmp_path):
    f = tmp_path / "broken.docx"
    f.write_bytes(b"PK\x03\x04garbage")
    with pytest.raises(ExtractionError):
        extract(f)


# --------------------------------------------------------------------------- CLI

def test_cli_extract(capsys):
    assert main(["extract", str(SAMPLES / "cv_ro.pdf")]) == 0
    out = capsys.readouterr().out
    assert "Data nașterii" in out
    assert "[PDF," in out


def test_cli_extract_error_exit_code(capsys):
    assert main(["extract", "no_such_file.pdf"]) == 1
    assert "not found" in capsys.readouterr().err


def test_cli_regex_list(capsys):
    assert main(["regex"]) == 0
    out = capsys.readouterr().out
    assert "EMAIL" in out and "DATE_RANGE" in out


def test_cli_regex_try_text(capsys):
    assert main(["regex", "phone", "Tel: 0745.123.456 and 2019 2020 2021"]) == 0
    out = capsys.readouterr().out
    assert "1 match(es)" in out and "'0745.123.456'" in out


def test_cli_regex_on_file(capsys):
    assert main(["regex", "EMAIL_OBFUSCATED", "--file", str(SAMPLES / "cv_messy.txt")]) == 0
    assert "2 match(es)" in capsys.readouterr().out


def test_cli_regex_skills_split(capsys):
    assert main(["regex", "SKILLS_SPLIT", "C++, C# • .NET / Node.js"]) == 0
    assert "C++ | C# | .NET | Node.js" in capsys.readouterr().out


def test_cli_regex_unknown_name(capsys):
    assert main(["regex", "NOPE", "x"]) == 1
    assert "unknown regex" in capsys.readouterr().err
