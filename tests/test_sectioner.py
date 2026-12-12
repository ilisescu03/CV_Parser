"""Tests for cv_parser.sectioner.split_sections()."""

from cv_parser.sectioner import split_sections


def test_basic_split_keeps_order_and_header():
    text = "John Doe\njohn@example.com\n\nEXPERIENCE\nDev at X\n2019 - 2021\n\nEDUCATION\nBSc, Uni\n\nSkills\nPython"
    sections = split_sections(text)
    assert list(sections) == ["header", "experience", "education", "skills"]
    assert sections["header"].text == "John Doe\njohn@example.com"
    assert sections["experience"].non_empty_lines == ["Dev at X", "2019 - 2021"]
    assert sections["experience"].titles == ["EXPERIENCE"]


def test_inline_content_becomes_first_line():
    sections = split_sections("Skills: Python, Go\nDocker\nLanguages: English (C1)")
    assert sections["skills"].lines == ["Python, Go", "Docker"]
    assert sections["languages"].lines == ["English (C1)"]


def test_same_section_twice_is_merged():
    text = "Technical Skills\nPython\nEducation\nBSc\nCompetențe digitale\nFigma"
    sections = split_sections(text)
    assert sections["skills"].non_empty_lines == ["Python", "Figma"]
    assert sections["skills"].titles == ["Technical Skills", "Competențe digitale"]


def test_no_header_when_cv_starts_with_a_heading():
    assert "header" not in split_sections("EXPERIENCE\nDev\n")


def test_no_headings_at_all():
    sections = split_sections("Jane Doe\njane@example.com")
    assert list(sections) == ["header"]


def test_romanian_and_numbered_headings():
    text = "Ana Pop\n1. Experiență profesională\nX\nII) Educație și formare\nY\nLimbi străine\nEngleză – C1"
    assert list(split_sections(text)) == ["header", "experience", "education", "languages"]


def test_sentence_containing_heading_word_is_not_a_heading():
    sections = split_sections("Summary\nI have experience with Python and education in CS.")
    assert list(sections) == ["summary"]
