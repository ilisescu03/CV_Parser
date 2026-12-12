"""End-to-end: parse every sample CV and check the expected result."""

import json
from datetime import date
from pathlib import Path

import pytest

from cv_parser.cli import main
from cv_parser.parser import parse_file, parse_text

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
TODAY = date(2026, 12, 12)


def parse(name: str) -> dict:
    return parse_file(SAMPLES / name, today=TODAY).to_dict()


def jobs(cv: dict) -> list[tuple]:
    return [(e["title"], e["company"], e["start"], e["end"]) for e in cv["experience"]]


def schools(cv: dict) -> list[tuple]:
    return [(e["degree_level"], e["institution"], e["start"], e["end"], e["gpa"]) for e in cv["education"]]


def langs(cv: dict) -> list[tuple]:
    return [(lang["language"], lang["level"]) for lang in cv["languages"]]


def test_english_pdf():
    cv = parse("cv_en.pdf")
    assert cv["name"] == "John A. Carter"
    assert cv["emails"] == ["john.carter+jobs@example.com"]
    assert cv["phones"] == ["+442079460958"]
    assert cv["links"] == {"linkedin": "linkedin.com/in/john-carter-dev", "github": "github.com/jcarter-dev",
                           "website": "www.johncarter.example.com", "other": []}
    assert cv["date_of_birth"] == "1998-03-14"
    assert cv["driving_license"] == ["B"]
    assert cv["summary"].startswith("Backend developer with 5+ years")
    assert jobs(cv) == [
        ("Senior Software Engineer", "Northwind Analytics Ltd.", "2022-01", "present"),
        ("Software Developer", "Contoso Systems", "2019-06", "2021-12"),
        ("Part-time Tutor", "City College (overlapping role)", "2020-09", "2021-06"),
    ]
    assert cv["experience"][0]["description"][0].startswith("Designed microservices")
    assert schools(cv) == [("bachelor", "University of Manchester", "2016", "2019", "3.8")]
    assert cv["education"][0]["field_of_study"] == "Computer Science"
    for skill in ("Python", "Go", "C#", "C++", ".NET", "Node.js", "PostgreSQL", "FastAPI", "Jenkins"):
        assert skill in cv["skills"]
    assert langs(cv) == [("English", "native"), ("French", "B2"), ("German", "A2")]
    assert cv["certifications"] == ["AWS Certified Developer – Associate (2023)"]
    assert cv["total_experience_years"] == 7.6    # the overlapping tutor role is not counted twice
    assert cv["stated_experience_years"] == 5.0
    assert cv["warnings"] == []


def test_romanian_pdf():
    cv = parse("cv_ro.pdf")
    assert cv["name"] == "Ana-Maria Popescu"          # found despite the two-column header
    assert cv["emails"] == ["ana.popescu@example.ro"]
    assert cv["phones"] == ["+40745123456"]
    assert cv["date_of_birth"] == "2001-07-05"
    assert cv["address"] == "Str. Universității nr. 13, bl. A2, ap. 4, 720229 Suceava"
    assert (cv["postal_code"], cv["city"]) == ("720229", "Suceava")
    assert cv["driving_license"] == ["B", "BE"]
    assert jobs(cv) == [
        ("Programator Junior", "Bucovina Soft SRL", "2023-03", "present"),
        ("Stagiar dezvoltare software", "Tech Nord SA", "2022-07", "2022-09"),
    ]
    assert schools(cv) == [
        ("bachelor", "Universitatea Ștefan cel Mare din Suceava", "2019", "2023", "9.45"),
        ("highschool", 'Liceul Teoretic "Mihai Eminescu"', "2015", "2019", None),
    ]
    assert cv["skills"][:8] == ["Java", "Spring Boot", "Angular", "TypeScript", "MySQL", "Git", "Docker", "Linux"]
    assert langs(cv) == [("Romanian", "native"), ("English", "C1"), ("French", "B1")]


def test_docx_with_tables():
    cv = parse("cv_tables.docx")
    assert cv["name"] == "Mihai-Ionuț Dumitrescu"     # not "Curriculum Vitae"
    assert cv["emails"] == ["mihai.dumitrescu@example.com"]
    assert cv["phones"] == ["+40230524801", "+40722000111"]
    assert cv["links"]["website"] == "https://mihaid.example.dev/"
    assert jobs(cv) == [
        ("Data Engineer", "Fabrikam Data SRL", "2021-03", "present"),
        ("QA Engineer", "Litware Inc.", "2019", "2021"),
    ]
    assert schools(cv) == [
        ("master", "Universitatea Politehnica București", "2019", "2021", None),
        ("bachelor", "Facultatea de Automatică și Calculatoare", "2015", "2019", "8.90"),
    ]
    assert cv["education"][0]["field_of_study"] == "Data Science"
    assert langs(cv) == [("English", "C1/C2"), ("Spanish", "fluent")]


def test_europass_html():
    cv = parse("cv_europass.html")
    assert cv["name"] == "Elena Ionescu"
    assert cv["emails"] == ["elena.ionescu@example.org"]   # not the one hidden in <script>
    assert cv["phones"] == ["+40264555019"]
    assert cv["links"] == {"linkedin": "linkedin.com/in/elena-ionescu-ux", "github": "github.com/elena-ux",
                           "website": None, "other": ["github.com/orgs/some-org"]}
    assert cv["date_of_birth"] == "1995-11-23"
    assert (cv["postal_code"], cv["city"]) == ("400129", "Cluj-Napoca")
    assert jobs(cv) == [
        ("UX Designer & Front-end Developer", "Adatum Creative SRL", "2020-01", "present"),
        ("Web Developer", "Proseware Web", "2017-02", "2019-12"),
    ]
    assert schools(cv) == [
        ("master", "Universitatea Babeș-Bolyai", "2017", "2019", None),
        ("bachelor", "Facultatea de Matematică și Informatică", "2014", "2017", None),
    ]
    assert cv["skills"][:6] == ["HTML", "CSS", "JavaScript", "React", "Figma", "Node.js"]
    assert langs(cv) == [("English", "C2"), ("German", "B1")]


def test_messy_text():
    cv = parse("cv_messy.txt")
    assert cv["name"] == "Radu Andrei-Cosmin"
    assert cv["emails"] == ["radu.andrei@example.com", "radu@example.net"]
    assert cv["phones"] == ["+40722123456", "+40215550123 ext. 12"]   # and not "2018 2019 2020 2021"
    assert cv["links"]["website"] == "example.com/radu-portfolio/"
    assert jobs(cv) == [
        ("Full-stack developer", "Tailspin Toys", "2020-05", "present"),
        ("Junior Developer", "Wingtip SRL", "2018", "2020"),
    ]
    assert schools(cv) == [
        ("doctorate", "Universitatea Tehnică din Cluj-Napoca", "2021", "present", None),
        ("bachelor", "Universitatea Ștefan cel Mare Suceava", "2014", "2018", None),
    ]
    for skill in ("C++", "C#", "ASP.NET Core", ".NET", "Node.js", "Git"):
        assert skill in cv["skills"]
    assert langs(cv) == [("English", "C1"), ("Italian", "B2"), ("Romanian", "native")]


def test_scanned_pdf():
    cv = parse("cv_scanned.pdf")
    assert cv["name"] is None and cv["emails"] == [] and cv["experience"] == []
    assert any("scanned" in w for w in cv["warnings"])


def test_parse_text_directly():
    cv = parse_text("Jane Doe\njane.doe@example.com\nSkills: Python, SQL", today=TODAY).to_dict()
    assert (cv["name"], cv["emails"], cv["skills"]) == ("Jane Doe", ["jane.doe@example.com"], ["Python", "SQL"])


def test_result_is_json_serialisable():
    for name in ("cv_en.pdf", "cv_ro.pdf", "cv_tables.docx", "cv_europass.html", "cv_messy.txt"):
        data = parse_file(SAMPLES / name, today=TODAY).to_dict(include_sections=True)
        assert json.loads(json.dumps(data, ensure_ascii=False)) == data
        assert "experience" in data["sections"]


# =========================================================================== CLI

def test_cli_parse_prints_json(capsys):
    assert main(["parse", str(SAMPLES / "cv_messy.txt"), "-f", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["name"] == "Radu Andrei-Cosmin"


def test_cli_parse_writes_file(tmp_path, capsys):
    out = tmp_path / "result.json"
    assert main(["parse", str(SAMPLES / "cv_ro.pdf"), "-o", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["city"] == "Suceava"


def test_cli_parse_bad_file(capsys):
    assert main(["parse", "missing.pdf"]) == 1
    assert "not found" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["cv_scanned.pdf"])
def test_cli_parse_warns_on_stderr(name, capsys):
    assert main(["parse", str(SAMPLES / name), "-f", "json"]) == 0
    assert "scanned" in capsys.readouterr().err
