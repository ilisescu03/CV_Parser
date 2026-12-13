"""Tests for Phase 4: formatters, CLI parse/batch options, the interactive menu and the web interface."""

import csv
import io
import json
import shutil
from datetime import date
from pathlib import Path

import pytest
from rich.console import Console

from cv_parser import formatters as fmt
from cv_parser.cli import main
from cv_parser.menu import run_menu
from cv_parser.parser import parse_file

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
TODAY = date(2026, 12, 12)


@pytest.fixture(scope="module")
def ro() -> dict:
    return parse_file(SAMPLES / "cv_ro.pdf", today=TODAY).to_dict()


def rich_text(render, *args) -> str:
    console = Console(file=io.StringIO(), width=120, color_system=None)
    render(*args, console=console)
    return console.file.getvalue()


# =========================================================================== formatters

@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        ("name,email,phone", ["name", "emails", "phones"]),
        (" Skills , languages ", ["skills", "languages"]),
        ("jobs,school,dob", ["experience", "education", "date_of_birth"]),
        ("linkedin,github", ["links"]),
        (None, None),
        ("", None),
    ],
)
def test_resolve_fields(spec, expected):
    assert fmt.resolve_fields(spec) == expected


def test_resolve_fields_unknown():
    with pytest.raises(ValueError, match="unknown field"):
        fmt.resolve_fields("name,salary")


def test_select_fields_keeps_source_and_warnings(ro):
    data = fmt.select_fields(ro, ["name"])
    assert set(data) == {"source", "format", "warnings", "name"}


def test_csv_flattening(ro):
    rows = list(csv.DictReader(io.StringIO(fmt.to_csv([ro]))))
    assert len(rows) == 1
    row = rows[0]
    assert row["name"] == "Ana-Maria Popescu"
    assert row["driving_license"] == "B; BE"
    assert row["experience"].startswith("Programator Junior @ Bucovina Soft SRL (2023-03 – present)")
    assert row["languages"] == "Romanian (native); English (C1); French (B1)"
    assert row["linkedin"] == "" and row["total_experience_years"] == "4.1"


def test_csv_union_of_columns():
    text = fmt.to_csv([{"source": "a", "name": "A"}, {"source": "b", "emails": ["b@example.com"]}])
    rows = list(csv.DictReader(io.StringIO(text)))
    assert rows[0]["emails"] == "" and rows[1]["emails"] == "b@example.com"


def test_table_output(ro):
    out = rich_text(fmt.print_table, ro)
    for snippet in ("Ana-Maria Popescu", "ana.popescu@example.ro", "Bucovina Soft SRL", "Licență",
                    "Skills (10)", "English C1"):
        assert snippet in out


def test_table_output_shows_warnings():
    out = rich_text(fmt.print_table, parse_file(SAMPLES / "cv_scanned.pdf").to_dict())
    assert "(name not found)" in out and "scanned" in out


def test_plain_text_output(ro):
    text = fmt.to_text(ro)
    assert text.startswith("== Ana-Maria Popescu ==")
    assert "Programator Junior @ Bucovina Soft SRL" in text


def test_batch_table():
    rows = [parse_file(SAMPLES / n).to_dict() for n in ("cv_en.pdf", "cv_scanned.pdf")]
    out = rich_text(fmt.print_batch_table, rows)
    assert "2 CV(s)" in out and "John A. Carter" in out and "no usable text layer" in out


def test_highlights_do_not_overlap_and_cover_key_fields():
    text = "Ana Pop\nEmail: ana@example.ro\nTel: 0745 123 456\nEXPERIENCE\nDev – Acme SRL\n2019 – 2021"
    spans = fmt.find_highlights(text)
    names = {name for _, _, name in spans}
    assert {"NAME", "EMAIL", "PHONE", "SECTION_HEADER", "DATE_RANGE"} <= names
    for (a1, b1, _), (a2, b2, _) in zip(spans, spans[1:]):
        assert b1 <= a2
    # DATE_RANGE wins over the two DATE matches inside it
    assert ("2019 – 2021", "DATE_RANGE") in [(text[a:b], n) for a, b, n in spans]


def test_segments_rebuild_the_text():
    text = "Mail: a@example.com, tel 0722 123 456."
    pieces = fmt.segments(text, fmt.find_highlights(text))
    assert "".join(piece for piece, _ in pieces) == text
    assert ("a@example.com", "EMAIL") in pieces


# =========================================================================== CLI: parse

def test_parse_table_default(capsys):
    assert main(["parse", str(SAMPLES / "cv_en.pdf")]) == 0
    out = capsys.readouterr().out
    assert "John A. Carter" in out and "Experience" in out


def test_parse_json_with_fields(capsys):
    assert main(["parse", str(SAMPLES / "cv_en.pdf"), "-f", "json", "--fields", "name,email"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["name"] == "John A. Carter" and data["emails"] == ["john.carter+jobs@example.com"]
    assert "skills" not in data


def test_parse_csv_to_screen(capsys):
    assert main(["parse", str(SAMPLES / "cv_messy.txt"), "--format", "csv", "--fields", "name,phones"]) == 0
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert rows[0]["phones"] == "+40722123456; +40215550123 ext. 12"


@pytest.mark.parametrize(("suffix", "check"), [
    (".json", lambda p: json.loads(p.read_text(encoding="utf-8"))["city"] == "Suceava"),
    (".csv", lambda p: p.read_bytes().startswith(b"\xef\xbb\xbf") and "Suceava" in p.read_text(encoding="utf-8-sig")),
    (".txt", lambda p: "Ana-Maria Popescu" in p.read_text(encoding="utf-8")),
])
def test_parse_format_from_output_extension(tmp_path, capsys, suffix, check):
    out = tmp_path / f"result{suffix}"
    assert main(["parse", str(SAMPLES / "cv_ro.pdf"), "-o", str(out)]) == 0
    assert check(out)
    assert "Saved" in capsys.readouterr().out


def test_parse_unknown_field(capsys):
    assert main(["parse", str(SAMPLES / "cv_en.pdf"), "--fields", "salary"]) == 1
    assert "unknown field" in capsys.readouterr().err


# =========================================================================== CLI: batch

def test_batch_table(capsys, monkeypatch):
    monkeypatch.setenv("COLUMNS", "160")          # a wide terminal, so names are not wrapped
    assert main(["batch", str(SAMPLES)]) == 0
    out = capsys.readouterr().out
    assert "6 CV(s)" in out and "Elena Ionescu" in out


def test_batch_csv_file(tmp_path, capsys):
    out = tmp_path / "all.csv"
    assert main(["batch", str(SAMPLES), "-o", str(out), "--fields", "name,emails"]) == 0
    rows = list(csv.DictReader(io.StringIO(out.read_text(encoding="utf-8-sig"))))
    assert len(rows) == 6
    assert {"source", "name", "emails", "warnings"} <= set(rows[0])
    assert "Radu Andrei-Cosmin" in [r["name"] for r in rows]


def test_batch_json_and_broken_file(tmp_path, capsys):
    shutil.copy(SAMPLES / "cv_messy.txt", tmp_path / "good.txt")
    (tmp_path / "broken.pdf").write_bytes(b"%PDF-1.7 broken")
    (tmp_path / "notes.xyz").write_text("ignored: unknown extension")
    assert main(["batch", str(tmp_path), "-f", "json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [Path(r["source"]).name for r in rows] == ["broken.pdf", "good.txt"]
    assert rows[0]["warnings"][0].startswith("Error:")
    assert rows[1]["name"] == "Radu Andrei-Cosmin"


def test_batch_recursive(tmp_path, capsys):
    (tmp_path / "sub").mkdir()
    shutil.copy(SAMPLES / "cv_messy.txt", tmp_path / "sub" / "cv.txt")
    assert main(["batch", str(tmp_path)]) == 1                 # nothing at the top level
    capsys.readouterr()
    assert main(["batch", str(tmp_path), "-r", "-f", "json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [r["name"] for r in rows] == ["Radu Andrei-Cosmin"]


def test_batch_errors(tmp_path, capsys):
    assert main(["batch", str(tmp_path / "nope")]) == 1
    assert "Not a folder" in capsys.readouterr().err
    assert main(["batch", str(tmp_path)]) == 1
    assert "No CV files" in capsys.readouterr().err


# =========================================================================== menu

def run(inputs: list[str]) -> tuple[int, str]:
    answers = iter(inputs)
    printed: list[str] = []

    def fake_input(prompt: str) -> str:
        printed.append(prompt)
        return next(answers)          # StopIteration -> treated like EOF below

    def safe_input(prompt: str) -> str:
        try:
            return fake_input(prompt)
        except StopIteration:
            raise EOFError from None

    code = run_menu(input_fn=safe_input, print_fn=lambda *a, **k: printed.append(" ".join(map(str, a))))
    return code, "\n".join(printed)


def test_menu_parse_show_field_and_export(tmp_path, capsys):
    target = tmp_path / "out.json"
    code, out = run(["1", f'"{SAMPLES / "cv_messy.txt"}"',     # quoted path, as Windows copies it
                     "3", "email",
                     "4", "json", str(target),
                     "0"])
    assert code == 0
    assert "Radu Andrei-Cosmin" in capsys.readouterr().out       # table printed by rich
    assert '"radu.andrei@example.com"' in out
    assert json.loads(target.read_text(encoding="utf-8"))["name"] == "Radu Andrei-Cosmin"
    assert out.endswith("Bye!")


def test_menu_folder_and_csv_export(tmp_path, capsys):
    target = tmp_path / "all.csv"
    code, out = run(["2", str(SAMPLES), "3", "1", "4", "csv", str(target), "0"])
    assert code == 0
    assert "6 CV(s)" in capsys.readouterr().out
    assert "Elena Ionescu: Elena Ionescu" in out                 # field 1 = name, for each CV
    assert len(list(csv.DictReader(io.StringIO(target.read_text(encoding="utf-8-sig"))))) == 6


def test_menu_regex_playground():
    code, out = run(["5", "phone", "Tel: 0745.123.456", "nope", "", "0"])
    assert code == 0
    assert "regular expressions" in out
    assert "'0745.123.456'" in out
    assert "Unknown regex name." in out


def test_menu_errors_and_eof():
    code, out = run(["3", "4", "9", "1", "missing.pdf", "2", "not_a_folder"])   # then input ends
    assert code == 0
    assert out.count("Parse a CV first") == 2
    assert "Unknown option" in out
    assert "not found" in out and "not a folder" in out
    assert out.endswith("Bye!")


# =========================================================================== web

@pytest.fixture()
def client():
    flask = pytest.importorskip("flask")  # noqa: F841
    from web.app import create_app
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def upload(client, name: str, data: bytes | None = None):
    content = data if data is not None else (SAMPLES / name).read_bytes()
    return client.post("/", data={"cv": (io.BytesIO(content), name)}, content_type="multipart/form-data")


def test_web_home(client):
    r = client.get("/")
    assert r.status_code == 200 and b'type="file"' in r.data


@pytest.mark.parametrize(("name", "expected"), [
    ("cv_en.pdf", "John A. Carter"), ("cv_tables.docx", "Mihai-Ionuț Dumitrescu"),
    ("cv_europass.html", "Elena Ionescu"), ("cv_messy.txt", "Radu Andrei-Cosmin"),
])
def test_web_parse_samples(client, name, expected):
    r = upload(client, name)
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert f'<h1 class="name">{expected}</h1>' in html
    assert "<mark" in html and "Download JSON" in html


def test_web_escapes_cv_content(client):
    evil = b"Jane Doe\njane@example.com\n<script>alert(1)</script>"
    html = upload(client, "evil.txt", evil).get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_web_errors(client):
    assert client.post("/", data={}, content_type="multipart/form-data").status_code == 400
    r = upload(client, "photo.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 50)
    assert r.status_code == 400 and "OCR" in r.get_data(as_text=True)


def test_web_scanned_pdf_warning(client):
    html = upload(client, "cv_scanned.pdf").get_data(as_text=True)
    assert "scanned" in html and "(name not found)" in html


def test_web_home_offers_samples_and_options(client):
    html = client.get("/").get_data(as_text=True)
    assert 'name="sample" value="cv_en.pdf"' in html
    assert 'name="anonymize"' in html and 'name="job"' in html


def test_web_sample_button_parses_the_sample(client):
    r = client.post("/", data={"sample": "cv_en.pdf"}, content_type="multipart/form-data")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert '<h1 class="name">John A. Carter</h1>' in html
    assert 'role="tablist"' in html and "Download CSV" in html


@pytest.mark.parametrize("sample", ["../README.md", "generate_samples.py", "cv_missing.pdf"])
def test_web_rejects_unknown_samples(client, sample):
    r = client.post("/", data={"sample": sample}, content_type="multipart/form-data")
    assert r.status_code == 400 and "Unknown sample" in r.get_data(as_text=True)


def test_web_options_survive_an_error(client):
    r = client.post("/", data={"job": "Python, 3 years", "anonymize": "on"}, content_type="multipart/form-data")
    html = r.get_data(as_text=True)
    assert r.status_code == 400
    assert "Python, 3 years</textarea>" in html and 'name="anonymize" checked' in html


def test_web_helpers():
    pytest.importorskip("flask")
    from web.app import headline, initials
    assert initials("Ana-Maria Popescu") == "AP"
    assert initials("Cher") == "C"
    assert initials("[NAME]") == "?" and initials(None) == "?"
    data = {"experience": [{"title": "Mentor", "kind": "volunteering"}, {"title": "Developer", "kind": "work"}],
            "total_experience_years": 7.6, "city": "Iași"}
    assert headline(data) == "Developer · 7.6 years of experience · Iași"
    assert headline({}) == ""
