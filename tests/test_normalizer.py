"""Edge cases for cv_parser.normalizer.normalize()."""

import pytest

from cv_parser.normalizer import normalize


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # Ligatures from PDF extraction
        ("conﬁguration", "configuration"),
        ("workﬂow", "workflow"),
        ("eﬃcient", "efficient"),
        # Space-like and invisible characters
        ("RADU Andrei", "RADU Andrei"),
        ("john​@example.com", "john@example.com"),
        ("﻿Name", "Name"),
        ("a b c", "a b c"),
        ("tab\tseparated", "tab separated"),
        # Romanian diacritics: cedilla -> comma below, both cases
        ("Data naşterii", "Data nașterii"),
        ("Experienţă", "Experiență"),
        ("Ştefan Ţurcanu", "Ștefan Țurcanu"),
        # Combining comma below composed into one character
        ("și", "și"),
        # Exotic dashes -> hyphen; en / em dash kept
        ("2019‑2021", "2019-2021"),
        ("−1", "-1"),
        ("2019 – 2021", "2019 – 2021"),
        ("May 2020 — Current", "May 2020 — Current"),
        # Curly quotes -> straight
        ("Liceul „Mihai Eminescu”", 'Liceul "Mihai Eminescu"'),
        ("O’Brien", "O'Brien"),
        # Whitespace
        ("  too    many   spaces  ", "too many spaces"),
        ("line1\r\nline2\rline3", "line1\nline2\nline3"),
        ("a\n\n\n\n\nb", "a\n\nb"),
        ("page1\fpage2", "page1\n\npage2"),
    ],
)
def test_character_cleanup(raw, expected):
    assert normalize(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # Word split by a PDF line break is rejoined
        ("Full-stack devel-\noper", "Full-stack developer"),
        ("devel-\n   opment", "development"),
        ("aplica-\nții", "aplicații"),
        # Soft hyphen at a line break, and inside a word
        ("infor­\nmatics", "informatics"),
        ("infor­matics", "informatics"),
        # Number range split across lines keeps its hyphen
        ("2019-\n2021", "2019-2021"),
    ],
)
def test_dehyphenation(raw, expected):
    assert normalize(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "Ana-\nMaria",               # next line capitalised: could be a new line, leave it
        "Skills -\npython",          # space before the dash: a separator, not hyphenation
        "Full-stack developer",      # hyphen in the middle of a line is untouched
    ],
)
def test_dehyphenation_leaves_non_hyphenation_alone(raw):
    assert normalize(raw) == raw


def test_line_structure_is_preserved():
    raw = "NAME\nEmail: a@b.com\n\nEXPERIENCE\nJob one\n\n\n\nEDUCATION"
    assert normalize(raw).split("\n") == [
        "NAME", "Email: a@b.com", "", "EXPERIENCE", "Job one", "", "EDUCATION",
    ]


@pytest.mark.parametrize("raw", ["", "   ", "\n\n\n", "​ "])
def test_empty_input(raw):
    assert normalize(raw) == ""


def test_idempotent():
    raw = "conﬁg  devel-\noper naşterii „quote”"
    once = normalize(raw)
    assert normalize(once) == once
