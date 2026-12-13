"""Unit tests for the helpers in cv_parser.fields."""

from datetime import date

import pytest

from cv_parser import fields as F
from cv_parser.models import PartialDate, Period
from cv_parser.patterns import DATE_RANGE

TODAY = date(2026, 12, 12)


# =========================================================================== dates

@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2019", PartialDate(2019)),
        ("03/2020", PartialDate(2020, 3)),
        ("01.2020", PartialDate(2020, 1)),
        ("2021-03", PartialDate(2021, 3)),
        ("05.07.2001", PartialDate(2001, 7, 5)),
        ("2001-07-05", PartialDate(2001, 7, 5)),
        ("Jan 2022", PartialDate(2022, 1)),
        ("mar. 2023", PartialDate(2023, 3)),
        ("martie 2023", PartialDate(2023, 3)),
        ("iulie 2022", PartialDate(2022, 7)),
        ("noiembrie 2020", PartialDate(2020, 11)),
        ("14 March 1998", PartialDate(1998, 3, 14)),
        ("March 14, 1998", PartialDate(1998, 3, 14)),
        ("12 mai 2001", PartialDate(2001, 5, 12)),
    ],
)
def test_parse_date(text, expected):
    assert F.parse_date(text) == expected


@pytest.mark.parametrize("text", ["", "hello", "31.02.2020", "13/2020", "1850", "Mar"])
def test_parse_date_invalid(text):
    assert F.parse_date(text) is None


def period(text: str) -> Period:
    return F.parse_period(DATE_RANGE.search(text))


def test_parse_period_and_months():
    p = period("Jan 2022 – Present")
    assert p.is_current and p.start == PartialDate(2022, 1)
    assert p.months(TODAY) == 60                      # Jan 2022 .. Dec 2026
    assert period("06/2019 - 12/2021").months(TODAY) == 31
    assert period("2019 - 2021").months(TODAY) == 36   # year-only: Jan 2019 .. Dec 2021
    assert period("iulie 2022 - septembrie 2022").months(TODAY) == 3


def test_period_to_dict():
    assert period("2021-03 — now").to_dict() == {"start": "2021-03", "end": "present"}
    assert period("2016 – 2019").to_dict() == {"start": "2016", "end": "2019"}


def test_total_experience_merges_overlaps():
    periods = [period("06/2019 - 12/2021"), period("September 2020 to June 2021"), period("Jan 2022 – Present")]
    assert F.total_experience_months(periods, TODAY) == 31 + 60


def test_total_experience_gap_is_not_counted():
    periods = [period("01/2018 - 12/2018"), period("01/2020 - 12/2020")]
    assert F.total_experience_months(periods, TODAY) == 24


def test_total_experience_ignores_reversed_period():
    assert F.total_experience_months([period("2021 - 2019")], TODAY) == 0


# =========================================================================== contact

def test_emails_from_all_sources_deduplicated():
    text = "a.b@example.com\nA.B@EXAMPLE.COM\nc [at] example [dot] org"
    links = ["mailto:d@example.net?subject=Hi", "https://example.com"]
    assert F.extract_emails(text, links) == ["a.b@example.com", "c@example.org", "d@example.net"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("radu.andrei [at] example [dot] com", "radu.andrei@example.com"),
        ("radu(at)example.net", "radu@example.net"),
        ("JOHN AT MAIL DOT EXAMPLE DOT COM", "john@mail.example.com"),
        ("ion (arond) example (punct) ro", "ion@example.ro"),
    ],
)
def test_deobfuscate_email(text, expected):
    assert F.deobfuscate_email(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0745.123.456", "+40745123456"),
        ("0722 123 456", "+40722123456"),
        ("(0230) 524 801", "+40230524801"),
        ("0040 722 000 111", "+40722000111"),
        ("+44 20 7946 0958", "+442079460958"),
        ("+40 (21) 555-0123 ext. 12", "+40215550123 ext. 12"),
        ("+40-264-555-019", "+40264555019"),
        ("555 010 99999", "55501099999"),            # unknown national format: digits only
    ],
)
def test_normalize_phone(text, expected):
    assert F.normalize_phone(text) == expected


def test_phones_from_text_and_tel_links_deduplicated():
    assert F.extract_phones("Telefon: +40 264 555 019", ["tel:+40-264-555-019"]) == ["+40264555019"]


def test_links_are_classified():
    text = ("linkedin.com/in/jane-doe github.com/orgs/acme https://github.com/janedoe/ "
            "www.janedoe.example.com twitter.com/jane_doe/")
    links = F.extract_links(text, ["https://www.linkedin.com/in/jane-doe/"])
    assert links.linkedin == "linkedin.com/in/jane-doe"
    assert links.github == "github.com/janedoe"
    assert links.website == "www.janedoe.example.com"
    assert links.other == ["github.com/orgs/acme", "twitter.com/jane_doe/"]


def test_github_profile_is_derived_from_repository_links():
    links = F.extract_links("https://github.com/janedoe/my-repo https://github.com/janedoe/blog")
    assert links.github == "github.com/janedoe"
    assert links.other == ["https://github.com/janedoe/my-repo", "https://github.com/janedoe/blog"]


def test_repositories_of_several_owners_give_no_profile():
    links = F.extract_links("https://github.com/janedoe/my-repo https://github.com/acme/tool")
    assert links.github is None


def test_date_of_birth_iso():
    assert F.extract_date_of_birth("Date of birth: 14 March 1998") == "1998-03-14"
    assert F.extract_date_of_birth("Data nașterii: 05.07.2001") == "2001-07-05"
    assert F.extract_date_of_birth("born somewhere") is None


def test_address_postal_code_and_city():
    text = "Str. Universității nr. 13, bl. A2, ap. 4\n720229 Suceava, România"
    assert F.extract_address(text) == ("Str. Universității nr. 13, bl. A2, ap. 4, 720229 Suceava", "720229", "Suceava")
    assert F.extract_address("Bd. Eroilor nr. 7, 400129 Cluj-Napoca") == (
        "Bd. Eroilor nr. 7, 400129 Cluj-Napoca", "400129", "Cluj-Napoca")
    assert F.extract_address("nothing here") == (None, None, None)


def test_driving_license_categories():
    assert F.extract_driving_license("Permis de conducere categoriile A, B și C") == ["A", "B", "C"]
    assert F.extract_driving_license("Driving license category B1/BE") == ["B1", "BE"]
    assert F.extract_driving_license("no licence") == []


def test_stated_experience():
    assert F.extract_stated_experience("over 5+ years of experience") == 5.0
    assert F.extract_stated_experience("2,5 ani de experiență") == 2.5
    assert F.extract_stated_experience("nothing") is None


# =========================================================================== name

@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Ana-Maria POPESCU", "Ana-Maria Popescu"),
        ("RADU Andrei-Cosmin", "Radu Andrei-Cosmin"),
        ("ION-VLAD POP", "Ion-Vlad Pop"),
        ("John A. Carter", "John A. Carter"),
    ],
)
def test_tidy_name(name, expected):
    assert F.tidy_name(name) == expected


def test_name_prefers_header_and_skips_title_line():
    header = "CURRICULUM VITAE\nTel: 0745 123 456\nIoana Pop\nioana@example.com"
    assert F.extract_name(header, header, []) == "Ioana Pop"


def test_name_falls_back_to_email():
    assert F.extract_name("", "no name here", ["maria.ionescu@example.com"]) == "Maria Ionescu"
    assert F.extract_name("", "", ["contact@example.com"]) is None


# =========================================================================== title / company

@pytest.mark.parametrize(
    ("text", "title", "company"),
    [
        ("Senior Software Engineer at Northwind Analytics Ltd.", "Senior Software Engineer", "Northwind Analytics Ltd."),
        ("Programator Junior – Bucovina Soft SRL", "Programator Junior", "Bucovina Soft SRL"),
        ("Stagiar dezvoltare software, Tech Nord SA", "Stagiar dezvoltare software", "Tech Nord SA"),
        ("Full-stack developer @ Tailspin Toys", "Full-stack developer", "Tailspin Toys"),
        ("Data Engineer | Fabrikam Data SRL", "Data Engineer", "Fabrikam Data SRL"),
        ("Acme Systems | Backend Developer", "Backend Developer", "Acme Systems"),    # company first
        ("Contoso SRL – Programator", "Programator", "Contoso SRL"),
        ("Programator la Contoso", "Programator", "Contoso"),
        ("Developer – Acme, Inc.", "Developer", "Acme, Inc."),                         # dash before comma
        ("Freelancer", "Freelancer", None),
        ("", None, None),
    ],
)
def test_split_title_company(text, title, company):
    assert F.split_title_company(text) == (title, company)


# =========================================================================== entries

def test_experience_heading_above_dates():
    lines = ["Backend Developer at Acme SRL", "2019 - 2021", "- Built APIs", "- Wrote tests",
             "QA Engineer, Contoso", "2017 - 2019", "Manual testing"]
    exp = F.extract_experience(lines, TODAY)
    assert [(e.title, e.company) for e in exp] == [("Backend Developer", "Acme SRL"), ("QA Engineer", "Contoso")]
    assert exp[0].description == ["Built APIs", "Wrote tests"]
    assert exp[1].description == ["Manual testing"]


def test_experience_dates_on_same_line():
    lines = ["Junior Developer, Wingtip SRL 2018–2020", "Full-stack developer @ Tailspin Toys (May 2020 — Current)"]
    exp = F.extract_experience(lines, TODAY)
    assert [(e.title, e.company, e.period.to_dict()["end"]) for e in exp] == [
        ("Junior Developer", "Wingtip SRL", "2020"), ("Full-stack developer", "Tailspin Toys", "present")]


def test_experience_title_above_company_and_dates():
    lines = ["UX Designer", "", "Adatum Creative SRL — 01.2020 – în prezent", "Figma prototypes", "",
             "Web Developer", "", "Proseware Web — feb. 2017 – dec. 2019"]
    exp = F.extract_experience(lines, TODAY)
    assert [(e.title, e.company) for e in exp] == [("UX Designer", "Adatum Creative SRL"),
                                                   ("Web Developer", "Proseware Web")]
    assert exp[0].description == ["Figma prototypes"]


def test_experience_dates_first_layout():
    lines = ["2020 - 2022", "Data Analyst, Fabrikam", "Dashboards in Power BI", "2018 - 2020",
             "Intern, Litware Inc.", "Excel reports"]
    exp = F.extract_experience(lines, TODAY)
    assert [(e.title, e.company) for e in exp] == [("Data Analyst", "Fabrikam"), ("Intern", "Litware Inc.")]
    assert exp[0].description == ["Dashboards in Power BI"]


def test_experience_long_description_line_is_not_a_heading():
    lines = ["Developer, Acme", "2019 - 2020",
             "Built a configuration service and a workflow engine in Node.js for many teams.",
             "Wingtip SRL 2020 - 2021"]
    exp = F.extract_experience(lines, TODAY)
    assert (exp[1].title, exp[1].company) == ("Wingtip SRL", None)


def test_experience_without_dates_is_ignored():
    assert F.extract_experience(["Freelance work", "Various projects"], TODAY) == []


def test_education_entries():
    lines = ["B.Sc. Computer Science, University of Manchester", "2016 – 2019 | GPA: 3.8/4.0",
             "Inginer, Facultatea de Automatică și Calculatoare, 2015 – 2019, media 8.90/10",
             "Liceul Teoretic \"Mihai Eminescu\", profil Matematică-Informatică", "2011 - 2015",
             "Ph.D. candidate, Universitatea Tehnică din Cluj-Napoca (2021 - prezent)"]
    edu = F.extract_education(lines)
    assert [(e.degree_level, e.institution, e.field_of_study, e.gpa, e.gpa_scale) for e in edu] == [
        ("bachelor", "University of Manchester", "Computer Science", "3.8", "4.0"),
        ("bachelor", "Facultatea de Automatică și Calculatoare", None, "8.90", "10"),
        ("highschool", 'Liceul Teoretic "Mihai Eminescu"', None, None, None),
        ("doctorate", "Universitatea Tehnică din Cluj-Napoca", None, None, None),
    ]
    assert edu[3].period.is_current


# =========================================================================== skills / languages / lists

def test_skills_section_and_dictionary():
    skills = F.extract_skills(["Python, C#, C++ • .NET / Node.js", "- CI/CD"],
                              "Built REST services with Go and Docker. We go to work. rest of text")
    assert skills[:6] == ["Python", "C#", "C++", ".NET", "Node.js", "CI/CD"]
    assert "REST" in skills and "Go" in skills and "Docker" in skills
    assert skills.count("Go") == 1            # "go" (lowercase word) is not the language


def test_skills_boundaries():
    skills = F.extract_skills([], "Languages: C1 level. ASP.NET Core and C++ only.")
    assert "C" not in skills and ".NET" not in skills
    assert "ASP.NET Core" in skills and "C++" in skills


def test_skills_canonical_spelling():
    assert F.extract_skills(["python, DOCKER, nodejs"], "") == ["Python", "Docker", "nodejs"]


@pytest.mark.parametrize(
    ("name", "expected"),
    [("Engleză", "English"), ("engleza", "English"), ("română", "Romanian"), ("Germană", "German"),
     ("FRENCH", "French"), ("maghiară", "Hungarian")],
)
def test_canonical_language(name, expected):
    assert F.canonical_language(name) == expected


@pytest.mark.parametrize(
    ("level", "expected"),
    [("c1", "C1"), ("C1 / C2", "C1/C2"), ("B2–C1", "B2-C1"), ("nativă", "native"), ("mediu", "intermediate"),
     ("Upper-Intermediate", "upper-intermediate"), ("foarte bun", "very good"), ("Fluent", "fluent")],
)
def test_canonical_level(level, expected):
    assert F.canonical_level(level) == expected


def test_languages_mother_tongue_first_and_deduplicated():
    langs = F.extract_languages("Engleză – C1\nEnglish (B2)\nLimba maternă: română\nRomanian: native")
    assert [(lang.language, lang.level) for lang in langs] == [("Romanian", "native"), ("English", "C1")]


def test_extract_list_and_summary():
    assert F.extract_list(["- AWS Developer", "", "• Scrum Master", "- AWS Developer"]) == ["AWS Developer", "Scrum Master"]
    assert F.extract_summary(["Backend developer", "with 5 years."]) == "Backend developer with 5 years."
    assert F.extract_summary([""]) is None
