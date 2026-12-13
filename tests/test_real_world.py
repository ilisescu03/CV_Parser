"""Regressions found by running the parser on real CVs (Phase 6).

The real files are not in the repository (they hold personal data); every case is
rebuilt here from fictional text that has the same layout.
"""

from datetime import date

import pytest

from cv_parser import fields as F
from cv_parser import patterns as P
from cv_parser.extractors import columns_text, find_sidebar_gutter, remove_repeated_margins
from cv_parser.normalizer import normalize
from cv_parser.parser import parse_text
from cv_parser.sectioner import split_sections

TODAY = date(2026, 12, 12)


# --------------------------------------------------------------------------- PDF layout

def _word(text, x0, bottom, width=None):
    return {"text": text, "x0": x0, "x1": x0 + (width or 6 * len(text)), "bottom": bottom}


def _sidebar_page():
    """A sidebar on the left (x < 170) and a main column on the right (x > 200),
    with lines on different baselines, like a two-column CV template."""
    words = []
    for n in range(12):                                   # sidebar: one line every 20 pt
        words += [_word("Side", 40, 100 + 20 * n), _word(f"line{n}", 80, 100 + 20 * n)]
    for n in range(30):                                   # main column: one line every 13 pt
        words += [_word("Main", 210, 93 + 13 * n), _word("column", 250, 93 + 13 * n), _word(f"t{n}", 300, 93 + 13 * n)]
    return words


def _label_page():
    """Europass: labels on the left on the same baselines as the content on the right."""
    words = []
    for n in range(20):
        words += [_word("Label", 60, 100 + 15 * n), _word("Content", 210, 100 + 15 * n),
                  _word(f"text{n}", 270, 100 + 15 * n)]
    return words


def test_sidebar_layout_is_detected_and_read_column_by_column():
    words = _sidebar_page()
    gutter = find_sidebar_gutter(words, 595)
    assert gutter is not None and 130 < gutter < 210
    lines = columns_text(words, gutter).split("\n")
    assert lines[:12] == [f"Side line{n}" for n in range(12)]       # whole sidebar first
    assert lines[12] == "Main column t0"


def test_label_layout_is_read_line_by_line():
    assert find_sidebar_gutter(_label_page(), 595) is None


def test_full_width_line_is_not_split_between_columns():
    words = _sidebar_page() + [_word("ABOUT", 40, 60), _word("ME", 90, 60),
                               _word("A", 40, 75), _word("paragraph", 52, 75), _word("across", 112, 75),
                               _word("the", 152, 75), _word("whole", 175, 75), _word("page", 210, 75)]
    gutter = find_sidebar_gutter(words, 595)
    text = columns_text(words, gutter)
    assert "A paragraph across the whole page" in text


def test_repeated_footer_is_removed_from_every_page():
    pages = ["Jane Doe\nWORK EXPERIENCE\nJob one\n© European Union, 2002-2013 | europass Page 1 / 3",
             "Jane Doe\nJob two\n© European Union, 2002-2013 | europass Page 2 / 3",
             "Jane Doe\nSKILLS\nPython\n© European Union, 2002-2013 | europass Page 3 / 3"]
    cleaned = remove_repeated_margins(pages)
    assert not any("European Union" in page for page in cleaned)
    assert cleaned[0].startswith("Jane Doe")                         # header kept on page 1
    assert "Jane Doe" not in cleaned[1] and "Job two" in cleaned[1]


def test_single_page_is_left_alone():
    assert remove_repeated_margins(["Page 1 / 1"]) == ["Page 1 / 1"]


def test_icon_font_glyphs_and_trademarks_are_dropped():
    assert normalize(" Str. Lunga 4\n jane@example.com") == "Str. Lunga 4\njane@example.com"
    assert normalize("Microsoft Office™ tools") == "Microsoft Office tools"


# --------------------------------------------------------------------------- sections

@pytest.mark.parametrize("line", ["PERSONAL SKILLS", "OTHER SKILLS", "ADDITIONAL INFORMATION",
                                  "Informații suplimentare", "LANGUAGE SKILLS"])
def test_more_section_headings(line):
    assert P.SECTION_HEADER.match(line)


@pytest.mark.parametrize("line", ["•Tech Stack: Unity, C#, Git", "• Skills: Python", "- Technologies: React"])
def test_bulleted_inline_label_is_not_a_heading(line):
    assert not P.SECTION_HEADER.match(line)


def test_tech_stack_bullets_stay_in_projects():
    text = "PROJECTS\nShop App\n•Tech Stack: React, Vite.\nLinks https://shop.example.com\nSKILLS\nPython"
    sections = split_sections(text)
    assert len(sections["projects"].lines) == 3
    assert sections["skills"].lines == ["Python"]


# --------------------------------------------------------------------------- contact fields

@pytest.mark.parametrize(("text", "expected"), [
    ("(+40) 0745123456", "+40745123456"),
    ("(+40) 745 123 456", "+40745123456"),
    ("(+40)0745123456", "+40745123456"),
    ("+40 0745 123 456", "+40745123456"),
    ("+44 (0)20 7946 0958", "+442079460958"),
    ("+40 745 123 456", "+40745123456"),
])
def test_bracketed_country_code_and_trunk_zero(text, expected):
    assert F.extract_phones(text) == [expected]


@pytest.mark.parametrize(("text", "expected"), [
    ("Str.Unirii, Pascani, Bloc 4, Ap.10", "Str.Unirii, Pascani, Bloc 4, Ap.10"),
    ("14-16 Harbour St, Old Town, Bergen", "14-16 Harbour St, Old Town, Bergen"),
    ("12B Baker St. London", "12B Baker St. London"),
])
def test_more_address_forms(text, expected):
    assert P.ADDRESS.search(text).group(0) == expected


def test_strategy_is_not_a_street():
    assert P.ADDRESS.search("Marketing strategy and planning") is None


def test_europass_driving_licence_with_bullet():
    assert F.extract_driving_license("Driving licence ▪ B") == ["B"]


def test_website_named_in_contact_block_wins():
    text = "CONTACT\njane.example.dev\nPROJECTS\nhttps://shop.example.app/ https://jane.example.dev"
    links = F.extract_links(text, ["https://shop.example.app/", "http://jane.example.dev"],
                            contact_text="CONTACT\njane.example.dev")
    assert links.website == "https://jane.example.dev"          # first spelling of the URL wins


def test_root_site_preferred_over_a_page():
    links = F.extract_links("https://studio.itch.io/game https://janedoe.dev")
    assert links.website == "https://janedoe.dev"


def test_url_cut_by_a_line_break_is_dropped():
    links = F.extract_links("https://github.com/jane/red-cat-\nRedemption", ["https://github.com/jane/red-cat-redemption"])
    assert links.other == ["https://github.com/jane/red-cat-redemption"]


# --------------------------------------------------------------------------- languages

def test_mother_tongue_list():
    langs = F.extract_languages("Mother tongue(s) Greek, English\nMOTHER TONGUE(S): Romanian")
    assert [(l.language, l.level) for l in langs] == [("Greek", "native"), ("English", "native"),
                                                      ("Romanian", "native")]


def test_europass_language_grid():
    text = ("Other language(s):\nEnglish\nListening B2\nSpoken production B2\nReading B2\n"
            "Spoken interaction B1\nWriting B2\nFrench\nListening A2\nReading A1\nWriting A2\n"
            "Levels: A1 and A2: Basic user; B1 and B2: Independent user")
    assert [(l.language, l.level) for l in F.extract_languages(text)] == [("English", "B2"), ("French", "A2")]


def test_language_name_without_grid_is_not_a_language_level():
    assert F.extract_languages("English\nSKILLS\nPython") == []


# --------------------------------------------------------------------------- skills

def test_skills_grouped_by_level_with_space_separated_names():
    lines = ["PROFICIENT", "Unity C# Git GitHub", "INTERMEDIATE", "C++ Python Java", "ENTRY LEVEL",
             "Node.js Blender AutoCAD"]
    assert F.extract_skills(lines, "") == ["Unity", "C#", "Git", "GitHub", "C++", "Python", "Java",
                                           "Node.js", "Blender", "AutoCAD"]


def test_europass_skills_prose_and_labels_are_skipped():
    lines = ["Mother tongue(s) Greek, English",
             "French B1/2 A1/2 A1/2 A1/2 A1/2",
             "Communication skills Good communication skills gained through experience in dissemination of",
             "audiences (scientists, policymakers, general public) and interaction with a broad spectrum of users.",
             "Computer skills ▪ Good command of Microsoft Office tools and CMS systems for managing websites",
             "Other skills ▪ Jewellery making, Internet Radio Show production",
             "Driving licence ▪ B"]
    assert F.extract_skills(lines, "") == ["Jewellery making", "Internet Radio Show production"]


def test_author_initial_is_not_the_c_language():
    assert F.extract_skills([], "Popescu A., Ionescu C., Pavel R., 2015. A study.") == []
    assert F.extract_skills([], "I write C and R code") == ["C", "R"]


# --------------------------------------------------------------------------- experience / education

def test_title_after_dates_company_on_next_line():
    lines = ["January 2012 – Current Press & Communications Officer",
             "Nordic Centre for Ocean Studies, Bergen, Norway.",
             "Press Officer for the AURORA project. Duties include:",
             "April 2006 – September 2006 Press Officer, The Tea Council, Leeds, UK. Responsibilities included:",
             "• Monitoring daily media coverage."]
    jobs = F.extract_experience(lines, TODAY)
    assert [(j.title, j.company) for j in jobs] == [
        ("Press & Communications Officer", "Nordic Centre for Ocean Studies, Bergen, Norway"),
        ("Press Officer", "The Tea Council, Leeds, UK"),
    ]


def test_sentence_after_dates_is_not_taken_as_company():
    jobs = F.extract_experience(["2019 – 2021 Backend Developer", "Built the payment APIs for the shop."], TODAY)
    assert (jobs[0].title, jobs[0].company) == ("Backend Developer", None)


def test_url_is_removed_from_the_job_title():
    jobs = F.extract_experience(["June 2012 – November 2015 Project Assistant (http://project.example.eu/)"], TODAY)
    assert jobs[0].title == "Project Assistant"


def test_volunteering_is_listed_but_not_counted_as_work():
    text = ("Jane Doe\nVOLUNTEERING\n10/10/2024 – CURRENT Bacau\n"
            "PR & Fundraising Volunteer | Students Association\nSKILLS\nPython")
    result = parse_text(text, today=TODAY)
    assert [(e.title, e.company, e.kind) for e in result.experience] == [
        ("PR & Fundraising Volunteer", "Students Association", "volunteering")]
    assert result.total_experience_years is None
    assert "experience" not in result.missing


def test_europass_education_with_school_on_next_line():
    lines = ["2003-2004 MA Communication Studies (Merit)", "University of York, United Kingdom",
             "1999-2002 B.Sc (Hons) Marine Sciences", "University of Plymouth, United Kingdom",
             "1996-1999 International Baccalaureate", "Oslo International School, Oslo, Norway"]
    got = [(e.degree, e.degree_level, e.field_of_study, e.institution) for e in F.extract_education(lines)]
    assert got == [("MA", "master", "Communication Studies", "University of York"),
                   ("B.Sc", "bachelor", "Marine Sciences", "University of Plymouth"),
                   ("Baccalaureate", "highschool", None, "Oslo International School")]


def test_europass_education_place_after_dates_and_school_name_on_two_lines():
    lines = ["02/10/2023 – CURRENT Bacau, Romania",
             "Bachelor's Degree in Computer Science Vasile Alecsandri University Of",
             "Bacau - Faculty of Electrical Engineering and Computer Science",
             "Level in EQFEQF level 6",
             "11/09/2019 – 15/06/2023 Pascani, Romania",
             "Graduate Ion Creanga National College",
             "Level in EQFEQF level 4"]
    got = [(e.degree, e.degree_level, e.field_of_study, e.institution) for e in F.extract_education(lines)]
    assert got == [("Bachelor's", "bachelor", "Computer Science", "Vasile Alecsandri University Of Bacau"),
                   (None, "highschool", None, "Ion Creanga National College")]


def test_eqf_level_gives_the_degree_level():
    lines = ["2020 – 2022 Some Training Programme", "Institute of Arts", "Level in EQF: EQF level 7"]
    assert F.extract_education(lines)[0].degree_level == "master"


@pytest.mark.parametrize(("text", "level"), [("MA in History", "master"), ("BA English Studies", "bachelor"),
                                             ("MSc Data Science", "master")])
def test_bare_uppercase_degree_abbreviations(text, level):
    assert P.DEGREE.search(text).lastgroup == level


def test_lowercase_ma_is_a_romanian_word_not_a_degree():
    assert P.DEGREE.search("ma duc la facultate") is None


# --------------------------------------------------------------------------- anonymisation

from cv_parser.anonymizer import anonymize_text  # noqa: E402


@pytest.mark.parametrize("text", ["Lungu G., Popescu A., Marin E.", "Popescu, A., 2014.", "A. Popescu wrote",
                                  "Popescu A.M. and others"])
def test_name_in_citation_form_is_hidden(text):
    assert "Popescu" not in anonymize_text(text, "Ana Popescu")


def test_single_first_name_in_a_school_name_is_kept():
    assert anonymize_text("Liceul Mihai Eminescu", "Mihai Popa") == "Liceul Mihai Eminescu"


def test_known_link_without_scheme_is_hidden():
    out = anonymize_text("CONTACT\njanedoe.dev\nSee janedoe.dev/portfolio", "Jane Doe", ["http://janedoe.dev"])
    assert "janedoe" not in out


def test_url_glued_to_a_word_is_hidden():
    assert "github" not in anonymize_text("Linkshttps://github.com/jane/game", None)


def test_extract_anonymize_hides_the_file_name(tmp_path, capsys):
    from cv_parser.cli import main

    cv = tmp_path / "Jane Doe CV.txt"
    cv.write_text("Jane Doe\nEmail: jane@example.com\n", encoding="utf-8")
    assert main(["extract", str(cv), "--anonymize"]) == 0
    out = capsys.readouterr().out
    assert "[FILE].txt" in out and "Jane" not in out and "jane@" not in out
