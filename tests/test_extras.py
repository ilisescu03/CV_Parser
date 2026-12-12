"""Tests for Phase 5: completeness score and checks, anonymisation, job matching, and their interfaces."""

import io
import json
from datetime import date
from pathlib import Path

import pytest

from cv_parser import formatters as fmt
from cv_parser.anonymizer import anonymize_result, anonymize_text, name_regex
from cv_parser.cli import main
from cv_parser.matcher import level_rank, match_job, skill_requirements, split_required_optional
from cv_parser.menu import run_menu
from cv_parser.parser import parse_file, parse_text
from cv_parser.scoring import WEIGHTS

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
JOB = SAMPLES / "jobs" / "job_backend.txt"
TODAY = date(2026, 12, 12)


def cv(text: str):
    return parse_text(text, today=TODAY)


# =========================================================================== scoring

def test_weights_add_up_to_100():
    assert sum(WEIGHTS.values()) == 100


@pytest.mark.parametrize(("name", "score", "missing"), [
    ("cv_en.pdf", 95, ["address"]),
    ("cv_ro.pdf", 95, ["links"]),
    ("cv_europass.html", 100, []),
    ("cv_scanned.pdf", 0, ["name", "email", "phone", "experience", "education", "skills", "languages",
                           "links", "address"]),
])
def test_completeness_of_samples(name, score, missing):
    r = parse_file(SAMPLES / name, today=TODAY)
    assert (r.completeness, r.missing) == (score, missing)


def test_samples_have_no_issues():
    for name in ("cv_en.pdf", "cv_ro.pdf", "cv_tables.docx", "cv_europass.html", "cv_messy.txt"):
        assert parse_file(SAMPLES / name, today=TODAY).issues == [], name


def test_issue_name_guessed_from_email():
    r = cv("maria.ionescu@example.com\nSkills: Python")
    assert r.name == "Maria Ionescu"
    assert any("guessed from the email" in i for i in r.issues)


def test_issue_unlikely_age():
    assert any("unlikely age (6)" in i for i in cv("Jane Doe\nDate of birth: 01.01.2020").issues)
    assert not cv("Jane Doe\nDate of birth: 01.01.1995").issues


def test_issue_period_ends_before_start_and_future_start():
    r = cv("Jane Doe\nExperience\nDeveloper, Acme\n2021 - 2019\nTester, Contoso\n2030 - present")
    assert any("ends (2019) before it starts (2021)" in i for i in r.issues)
    assert any("starts in the future (2030)" in i for i in r.issues)


def test_issue_grade_above_scale():
    r = cv("Jane Doe\nEducation\nB.Sc. Physics, University of X\n2015 - 2018 | GPA: 4.5/4.0")
    assert any("higher than its scale" in i for i in r.issues)


def test_issue_stated_experience_more_than_dates():
    text = "Jane Doe\nSummary\n10 years of experience in QA\nExperience\nTester, Acme\n2020 - 2022"
    assert any("states 10 years" in i for i in cv(text).issues)
    # "5+ years" with more years in the dates is consistent: no issue
    text = "Jane Doe\nSummary\n5+ years of experience\nExperience\nTester, Acme\n2010 - 2022"
    assert not cv(text).issues


def test_issue_unknown_phone_format():
    assert any("not in a recognised" in i for i in cv("Jane Doe\nPhone: 555 010 99999").issues)


# =========================================================================== anonymizer

@pytest.mark.parametrize(("text", "expected"), [
    ("Ana-Maria POPESCU", "[NAME]"),
    ("POPESCU Ana-Maria", "[NAME]"),
    ("Contact Ana Popescu now", "Contact [NAME] now"),
    ("Liceul Mihai Eminescu", "Liceul Mihai Eminescu"),     # one part on its own is not the person
    ("Popescu", "Popescu"),
])
def test_name_regex(text, expected):
    regex = name_regex("Ana-Maria Popescu")
    assert regex.sub("[NAME]", text) == expected


def test_name_regex_with_initial():
    assert name_regex("John A. Carter").sub("[NAME]", "John A. Carter, CTO") == "[NAME], CTO"


def test_name_regex_none():
    assert name_regex(None) is None and name_regex("A. B.") is None


def test_anonymize_text_sample():
    from cv_parser.extractors import extract
    from cv_parser.normalizer import normalize
    text = normalize(extract(SAMPLES / "cv_messy.txt").text)
    out = anonymize_text(text, "Radu Andrei-Cosmin")
    for secret in ("RADU Andrei-Cosmin", "radu.andrei", "radu(at)", "0722 123 456", "555-0123", "radu-portfolio"):
        assert secret not in out
    for kept in ("[NAME]", "[EMAIL]", "[PHONE]", "[LINK]", "Tailspin Toys", "C++", "2018 2019 2020 2021"):
        assert kept in out


def test_anonymize_text_keeps_dob_label():
    assert anonymize_text("Data nașterii: 05.07.2001", None) == "Data nașterii: [DATE OF BIRTH]"


def test_anonymize_result():
    data = parse_file(SAMPLES / "cv_en.pdf", today=TODAY).to_dict(include_sections=True)
    data["summary"] = "John A. Carter is a backend developer. Mail john.carter+jobs@example.com"
    anon = anonymize_result(data)
    assert anon["name"] == "[NAME]" and anon["emails"] == ["[EMAIL]"] and anon["phones"] == ["[PHONE]"]
    assert anon["links"] == {"linkedin": "[LINK]", "github": "[LINK]", "website": "[LINK]", "other": []}
    assert anon["date_of_birth"] == "[DATE OF BIRTH]" and anon["source"] == "[FILE].pdf"
    assert anon["summary"] == "[NAME] is a backend developer. Mail [EMAIL]"
    assert "Carter" not in json.dumps(anon, ensure_ascii=False)
    assert anon["skills"] == data["skills"] and anon["experience"][0]["company"] == "Northwind Analytics Ltd."
    assert data["name"] == "John A. Carter"            # the original is not modified


# =========================================================================== matcher

def test_split_required_optional():
    req, opt = split_required_optional("Must: Python\nNice to have: Go, Rust\nalso Redis\n\nEnglish B2")
    assert "Python" in req and "English B2" in req
    assert "Go, Rust" in opt and "Redis" in opt and "Python" not in opt


def test_skill_requirements_alternatives():
    groups = skill_requirements("Python with FastAPI or Django, AWS/Azure, Java sau Kotlin, Docker and Kubernetes")
    assert groups == [["Python"], ["FastAPI", "Django"], ["AWS", "Azure"], ["Java", "Kotlin"],
                      ["Docker"], ["Kubernetes"]]


@pytest.mark.parametrize(("level", "rank"), [("A1", 1), ("B2", 4), ("C1/C2", 6), ("native", 6), ("fluent", 5),
                                             ("intermediate", 3), (None, 0), ("??", 0)])
def test_level_rank(level, rank):
    assert level_rank(level) == rank


def test_match_sample_cvs():
    job = JOB.read_text(encoding="utf-8")
    en = match_job(parse_file(SAMPLES / "cv_en.pdf", today=TODAY), job)
    assert en.score == 100
    assert en.required_skills == ["Python", "FastAPI / Django", "PostgreSQL", "Docker", "Kubernetes", "AWS", "CI/CD"]
    assert en.matched_skills[1] == "FastAPI" and en.missing_skills == []
    assert en.optional_skills == ["Go", "Redis", "Terraform", "GraphQL"] and en.matched_optional == ["Go", "Redis"]
    assert (en.required_years, en.required_degree) == (3.0, "bachelor")
    assert en.required_languages == [{"language": "English", "level": "B2"}]

    ro = match_job(parse_file(SAMPLES / "cv_ro.pdf", today=TODAY), job)
    assert ro.missing_skills == ["FastAPI / Django", "PostgreSQL", "Kubernetes", "AWS", "CI/CD"]
    assert ro.criteria == {"skills": 29, "experience": 100, "degree": 100, "languages": 100}
    assert ro.score == 57


def test_match_language_and_degree_gaps():
    candidate = cv("Jane Doe\nEducation\nLicență, Universitatea X\n2015 - 2018\nLanguages\nEnglish - A2")
    m = match_job(candidate, "Master's degree required. English (C1) and German.")
    assert m.criteria["degree"] == 0
    assert m.language_gaps == ["English: needs C1, CV says A2", "German not listed in the CV"]
    assert m.criteria["languages"] == 0


def test_match_experience_partial():
    candidate = cv("Jane Doe\nExperience\nTester, Acme\n01/2024 - 12/2024")
    m = match_job(candidate, "At least 4 years of experience")
    assert m.candidate_years == 1.0 and m.criteria == {"experience": 25} and m.score == 25


def test_match_empty_job():
    m = match_job(cv("Jane Doe\nSkills: Python"), "We are a friendly team.")
    assert m.score == 0 and m.criteria == {}


# =========================================================================== CLI

def test_cli_parse_match_json(capsys):
    assert main(["parse", str(SAMPLES / "cv_en.pdf"), "-f", "json", "--match", str(JOB), "--fields", "name"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["job_match"]["score"] == 100 and "skills" not in data


def test_cli_parse_match_text_and_table(capsys):
    assert main(["parse", str(SAMPLES / "cv_ro.pdf"), "--match", "Python, Docker, Rust. English B2"]) == 0
    out = capsys.readouterr().out
    assert "Job match" in out and "Missing: Rust" in out


def test_cli_parse_match_missing_file(capsys):
    assert main(["parse", str(SAMPLES / "cv_ro.pdf"), "--match", "jobs/nope.txt"]) == 1
    assert "Job description file not found" in capsys.readouterr().err


def test_cli_parse_anonymize(capsys):
    assert main(["parse", str(SAMPLES / "cv_ro.pdf"), "-f", "json", "--anonymize"]) == 0
    out = capsys.readouterr().out
    assert "Popescu" not in out and "0745" not in out and '"[NAME]"' in out


def test_cli_parse_highlight(capsys):
    assert main(["parse", str(SAMPLES / "cv_messy.txt"), "--highlight", "--anonymize"]) == 0
    out = capsys.readouterr().out
    assert "regex matches" in out and "[EMAIL]" in out and "radu.andrei" not in out


def test_cli_highlight_needs_table(capsys):
    assert main(["parse", str(SAMPLES / "cv_messy.txt"), "--highlight", "-f", "json"]) == 1
    assert "--highlight" in capsys.readouterr().err


def test_cli_batch_match_csv_ranking(tmp_path, capsys, monkeypatch):
    out = tmp_path / "ranked.csv"
    assert main(["batch", str(SAMPLES), "--match", str(JOB), "-o", str(out), "--anonymize"]) == 0
    import csv
    rows = list(csv.DictReader(io.StringIO(out.read_text(encoding="utf-8-sig"))))
    assert {"match_score", "match_missing"} <= set(rows[0])
    assert all(r["name"] in ("[NAME]", "") for r in rows)
    monkeypatch.setenv("COLUMNS", "160")
    assert main(["batch", str(SAMPLES), "--match", str(JOB)]) == 0
    table = capsys.readouterr().out
    assert "best match first" in table and table.index("John A. Carter") < table.index("Elena Ionescu")


def test_cli_extract_anonymize(capsys):
    assert main(["extract", str(SAMPLES / "cv_europass.html"), "--anonymize"]) == 0
    out = capsys.readouterr().out
    assert "[NAME]" in out and "elena" not in out.lower() and "# Links" not in out


# =========================================================================== menu

def run(inputs):
    answers = iter(inputs)
    printed = []

    def fake_input(prompt):
        printed.append(prompt)
        try:
            return next(answers)
        except StopIteration:
            raise EOFError from None

    code = run_menu(input_fn=fake_input, print_fn=lambda *a, **k: printed.append(" ".join(map(str, a))))
    return code, "\n".join(printed)


def test_menu_match_and_highlight(capsys):
    code, out = run(["6", "7", "1", str(SAMPLES / "cv_en.pdf"), "6", str(JOB), "7", "0"])
    assert code == 0
    assert out.count("Parse a CV first") == 1 and "Parse a single CV first" in out
    shown = capsys.readouterr().out
    assert "Job match" in shown and "100% match" in shown and "regex matches" in shown


def test_menu_match_folder(capsys, monkeypatch):
    monkeypatch.setenv("COLUMNS", "160")
    code, _ = run(["2", str(SAMPLES), "6", "Python, Docker", "0"])
    assert code == 0 and "best match first" in capsys.readouterr().out


# =========================================================================== formatters / web

def test_table_shows_completeness_and_issues():
    data = cv("maria.ionescu@example.com").to_dict()
    console_out = io.StringIO()
    from rich.console import Console
    fmt.print_table(data, console=Console(file=console_out, width=120, color_system=None))
    text = console_out.getvalue()
    assert "Completeness" in text and "guessed from the email" in text


@pytest.fixture()
def client():
    pytest.importorskip("flask")
    from web.app import create_app
    return create_app().test_client()


def test_web_match_and_anonymize(client):
    data = {"cv": (io.BytesIO((SAMPLES / "cv_ro.pdf").read_bytes()), "CV_Popescu.pdf"),
            "job": JOB.read_text(encoding="utf-8"), "anonymize": "on"}
    html = client.post("/", data=data, content_type="multipart/form-data").get_data(as_text=True)
    assert "Job match" in html and "57%" in html and "Completeness" in html
    for secret in ("Popescu", "ana.popescu", "0745", "720229", "05.07.2001"):
        assert secret not in html
