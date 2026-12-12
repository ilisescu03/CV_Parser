"""Unit tests for every regex in cv_parser.patterns: positive cases, negative cases, edge cases."""

import re

import pytest

from cv_parser import patterns as P


def found(regex: re.Pattern, text: str, group: int | str = 0) -> list[str]:
    return [m.group(group) for m in regex.finditer(text)]


def section_keys(text: str) -> list[str]:
    keys = []
    for m in P.SECTION_HEADER.finditer(text):
        keys.extend(k for k, v in m.groupdict().items() if v is not None and k != "inline")
    return keys


# =========================================================================== registry

def test_registry_has_at_least_five_patterns():
    assert len(P.PATTERNS) >= 5  # course requirement


@pytest.mark.parametrize("name", list(P.PATTERNS))
def test_registry_examples_match(name):
    spec = P.PATTERNS[name]
    assert spec.description
    for example in spec.examples:
        assert spec.regex.search(example), f"{name} example does not match: {example!r}"


# =========================================================================== 1. EMAIL

@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Email: john.carter+jobs@example.com", "john.carter+jobs@example.com"),
        ("MIHAI.DUMITRESCU@EXAMPLE.COM", "MIHAI.DUMITRESCU@EXAMPLE.COM"),
        ("write to ana@mail.example.co.uk.", "ana@mail.example.co.uk"),         # trailing dot
        ("(contact: dev_team@sub-domain.example.org)", "dev_team@sub-domain.example.org"),
        ("mailto:elena.ionescu@example.org", "elena.ionescu@example.org"),
        ("e-mail:a.b@example.ro, tel", "a.b@example.ro"),                         # comma after
        ("x1@example.io", "x1@example.io"),
    ],
)
def test_email_positive(text, expected):
    assert found(P.EMAIL, text) == [expected]


@pytest.mark.parametrize(
    "text",
    [
        "john [at] example [dot] com",       # obfuscated: separate pattern
        "user@localhost",                     # no top-level domain
        "@example.com",                       # no local part
        "name@.example.com",                  # empty label
        "version 2.3@3",                      # not an address
        "john@example.c",                     # one-letter TLD
    ],
)
def test_email_negative(text):
    assert found(P.EMAIL, text) == []


def test_email_no_leading_or_trailing_dot_in_local_part():
    assert found(P.EMAIL, ".john@example.com") == []
    assert found(P.EMAIL, "john.@example.com") == []


# =========================================================================== 2. EMAIL_OBFUSCATED

@pytest.mark.parametrize(
    "text",
    [
        "radu.andrei [at] example [dot] com",
        "radu(at)example.net",
        "john {at} mail {dot} example {dot} com",
        "ana <at> example <dot> ro",
        "maria [@] example [dot] org",
        "ion (arond) example (punct) ro",                # Romanian words
        "JOHN AT EXAMPLE DOT COM",
        "john at example dot com",
    ],
)
def test_email_obfuscated_positive(text):
    assert found(P.EMAIL_OBFUSCATED, text) == [text]


@pytest.mark.parametrize(
    "text",
    [
        "Senior Engineer at Northwind.io",              # job title, not an email
        "Developer at Contoso Systems",
        "Meet me at noon",
        "john@example.com",                              # a normal email
        "radu [at] example",                             # no domain dot
    ],
)
def test_email_obfuscated_negative(text):
    assert found(P.EMAIL_OBFUSCATED, text) == []


# =========================================================================== 3. PHONE

@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Tel: 0745.123.456", "0745.123.456"),
        ("Mobile: 0722 123 456 ; Work", "0722 123 456"),
        ("+40 (21) 555-0123 ext. 12", "+40 (21) 555-0123 ext. 12"),
        ("Phone: +44 20 7946 0958", "+44 20 7946 0958"),
        ("0040 722 000 111", "0040 722 000 111"),
        ("(0230) 524 801", "(0230) 524 801"),
        ("+40-264-555-019", "+40-264-555-019"),
        ("0722123456", "0722123456"),
        ("+1 (555) 010-9999", "+1 (555) 010-9999"),
    ],
)
def test_phone_positive(text, expected):
    assert found(P.PHONE, text) == [expected]


def test_phone_two_numbers_separated_by_slash():
    assert found(P.PHONE, "(0230) 524 801 / 0040 722 000 111") == ["(0230) 524 801", "0040 722 000 111"]


@pytest.mark.parametrize(
    "text",
    [
        "2018 2019 2020 2021",          # list of years
        "2019 2020 2021",
        "2019-2021",                    # date range
        "05.07.2001",                   # date
        "23/11/1995",
        "720229 Suceava",               # postal code
        "192.168.100.200",              # IP address
        "GPA 3.8/4.0",
        "12345678",                     # only 8 digits
        "1234567890123456",             # 16 digits: too long
        "ISBN978-3-16-148410-0",        # inside a word
    ],
)
def test_phone_negative(text):
    assert found(P.PHONE, text) == []


# =========================================================================== 4. URL / LINKEDIN / GITHUB

@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("see https://github.com/jcarter-dev.", "https://github.com/jcarter-dev"),   # trailing dot
        ("www.johncarter.example.com", "www.johncarter.example.com"),
        ("Portfolio: example.com/radu-portfolio/", "example.com/radu-portfolio/"),
        ("(http://example.org/a?b=1&c=2)", "http://example.org/a?b=1&c=2"),
        ("Website | https://mihaid.example.dev/", "https://mihaid.example.dev/"),
        ("linkedin.com/in/elena-ionescu-ux", "linkedin.com/in/elena-ionescu-ux"),
    ],
)
def test_url_positive(text, expected):
    assert found(P.URL, text) == [expected]


@pytest.mark.parametrize(
    "text",
    [
        "Node.js, Vue.js and ASP.NET",          # technologies, not domains
        "john@example.com",                      # email domain
        "example.com",                            # bare domain without path: too ambiguous
        "C:/Users/file.txt",
        "3.8/4.0",
    ],
)
def test_url_negative(text):
    assert found(P.URL, text) == []


@pytest.mark.parametrize(
    ("text", "handle"),
    [
        ("linkedin.com/in/john-carter-dev", "john-carter-dev"),
        ("https://www.linkedin.com/in/elena-ionescu-ux/", "elena-ionescu-ux"),
        ("https://ro.linkedin.com/in/ana%C8%99", "ana%C8%99"),
        ("http://linkedin.com/pub/old-style", "old-style"),
        ("LinkedIn: LINKEDIN.COM/IN/Upper_Case", "Upper_Case"),
    ],
)
def test_linkedin_positive(text, handle):
    assert found(P.LINKEDIN, text, "handle") == [handle]


@pytest.mark.parametrize(
    "text",
    ["linkedin.com/company/acme", "linkedin.com/feed", "notlinkedin.com/in/x"],
)
def test_linkedin_negative(text):
    assert found(P.LINKEDIN, text) == []


@pytest.mark.parametrize(
    ("text", "handle"),
    [
        ("https://github.com/jcarter-dev", "jcarter-dev"),
        ("github.com/elena-ux", "elena-ux"),
        ("www.github.com/User123/repo-name", "User123"),
        ("GitHub: GITHUB.COM/a", "a"),
        ("http://github.com/x-y-z/", "x-y-z"),
    ],
)
def test_github_positive(text, handle):
    assert found(P.GITHUB, text, "handle") == [handle]


@pytest.mark.parametrize(
    "text",
    [
        "github.com/orgs/some-org",          # organisation page, not a user
        "github.com/topics/python",
        "https://github.com/features",
        "github.com/-bad-start",              # usernames can't start with "-"
        "github.com/double--dash",            # ...or contain "--"
        "mygithub.com/user",
    ],
)
def test_github_negative(text):
    assert found(P.GITHUB, text) == []


# =========================================================================== 5. DATE

@pytest.mark.parametrize(
    "text",
    [
        "03/2020", "01.2020", "2021-03", "Mar 2020", "mar. 2023", "March 2020", "martie 2020",
        "iulie 2022", "septembrie 2022", "feb. 2017", "14 March 1998", "March 14, 1998",
        "05.07.2001", "23/11/1995", "2001-07-05", "12 mai 2001", "Sept 2019", "noiembrie 2020",
    ],
)
def test_date_positive(text):
    assert found(P.DATE, text) == [text]


@pytest.mark.parametrize(
    "text",
    [
        "2020",               # a bare year is not a date on its own
        "13/2020",            # month 13
        "32.01.2020",         # day 32
        "Mar",                # no year
        "may be 2020",        # a word between month and year
        "v1.2020",            # glued to a word: a version, not January 2020
        "Martian 2020",       # "Mar" must be a whole word
    ],
)
def test_date_negative(text):
    assert found(P.DATE, text) == []


# =========================================================================== 6. DATE_RANGE

@pytest.mark.parametrize(
    ("text", "start", "end"),
    [
        ("Jan 2022 – Present", "Jan 2022", "Present"),
        ("06/2019 - 12/2021", "06/2019", "12/2021"),
        ("September 2020 to June 2021", "September 2020", "June 2021"),
        ("2016 – 2019", "2016", "2019"),
        ("2018–2020", "2018", "2020"),
        ("mar. 2023 – Prezent", "mar. 2023", "Prezent"),
        ("iulie 2022 - septembrie 2022", "iulie 2022", "septembrie 2022"),
        ("2021-03 — now", "2021-03", "now"),
        ("01.2020 – în prezent", "01.2020", "în prezent"),
        ("(2021 - prezent)", "2021", "prezent"),
        ("May 2020 — Current", "May 2020", "Current"),
        ("2015 până în 2019", "2015", "2019"),
        ("2020 - până în prezent", "2020", "până în prezent"),
        ("01.09.2019 - 30.06.2021", "01.09.2019", "30.06.2021"),
        ("2019 -> 2021", "2019", "2021"),
        ("2019-2021", "2019", "2021"),
    ],
)
def test_date_range_positive(text, start, end):
    m = P.DATE_RANGE.search(text)
    assert m, text
    assert (m.group("start"), m.group("end")) == (start, end)


@pytest.mark.parametrize(
    "text",
    [
        "2019",
        "Jan 2022",
        "0722-123-456",         # phone, no years
        "12-15 people",
        "2019 and 2021",        # "and" is not a range separator
        "Python 3-4 years",
        "2019 - Presentation",  # "Present" must be a whole word
    ],
)
def test_date_range_negative(text):
    assert found(P.DATE_RANGE, text) == []


def test_date_range_iso_month_not_read_as_range():
    # "2021-03" is March 2021 (start), not the years 2021 to 2003
    assert found(P.DATE_RANGE, "2021-03 - 2022-05", "start") == ["2021-03"]


# =========================================================================== 7. SECTION_HEADER

@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("WORK EXPERIENCE", "experience"),
        ("Professional Experience", "experience"),
        ("Experiență profesională", "experience"),
        ("Experiența profesională", "experience"),
        ("Experienta profesionala", "experience"),     # no diacritics
        ("1. Work Experience", "experience"),
        ("EDUCATION", "education"),
        ("Educație și formare", "education"),
        ("Studii", "education"),
        ("Skills", "skills"),
        ("Competențe digitale", "skills"),
        ("TECHNICAL SKILLS:", "skills"),
        ("Limbi străine", "languages"),
        ("Competențe lingvistice", "languages"),
        ("LANGUAGES", "languages"),
        ("Professional Summary", "summary"),
        ("Despre mine", "summary"),
        ("Certifications", "certifications"),
        ("Personal Projects", "projects"),
        ("== Interests ==", "interests"),
        ("II) Publications", "publications"),
        ("• Awards", "awards"),
    ],
)
def test_section_header_positive(text, key):
    assert section_keys(text) == [key]


def test_section_header_inline_content():
    m = P.SECTION_HEADER.search("Skills: C++, C#, Node.js")
    assert m.group("skills") and m.group("inline") == "C++, C#, Node.js"
    m = P.SECTION_HEADER.search("Experience:")
    assert m.group("experience") is not None and m.group("inline") == ""


@pytest.mark.parametrize(
    "text",
    [
        "I have experience with Python",       # heading word inside a sentence
        "Education is important",
        "- Skills improved",                    # bullet line
        "Limba | Nivel",
        "Skillset",                            # not a whole word
        "Data Engineer",
    ],
)
def test_section_header_negative(text):
    assert section_keys(text) == []


def test_section_header_multiline():
    text = "John Doe\nEXPERIENCE\nDev at X\n\nEDUCATION\nBSc"
    assert section_keys(text) == ["experience", "education"]


# =========================================================================== 8. NAME

@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("John A. Carter", "John A. Carter"),
        ("Ana-Maria POPESCU", "Ana-Maria POPESCU"),
        ("RADU Andrei-Cosmin", "RADU Andrei-Cosmin"),
        ("Name | Mihai-Ionuț Dumitrescu", "Mihai-Ionuț Dumitrescu"),
        ("Nume și prenume: Ștefan Țurcanu", "Ștefan Țurcanu"),
        ("Elena Ionescu", "Elena Ionescu"),
        ("Seán O'Brien", "Seán O'Brien"),
        ("Ludwig van Beethoven", "Ludwig van Beethoven"),
        ("Ronald McDonald", "Ronald McDonald"),
        ("  Ioana Maria Pop  ", "Ioana Maria Pop"),
    ],
)
def test_name_positive(text, name):
    assert found(P.NAME, text, "name") == [name]


@pytest.mark.parametrize(
    "text",
    [
        "Curriculum Vitae",
        "CURRICULUM VITAE",
        "Work Experience",                  # section heading
        "Educație și formare",
        "Data Engineer",                     # job title
        "Senior Software Engineer",
        "Bucovina Soft SRL",                 # company
        "Universitatea Babeș-Bolyai",
        "john carter",                       # not capitalised
        "Elena",                             # one word only
        "Email: john@example.com",
        "Tel: 0745.123.456",
    ],
)
def test_name_negative(text):
    assert found(P.NAME, text) == []


def test_name_finds_line_in_multiline_text():
    text = "Tel: 0745.123.456\nAna-Maria POPESCU\nE-mail: ana@example.ro"
    assert found(P.NAME, text, "name") == ["Ana-Maria POPESCU"]


# =========================================================================== 9. DEGREE

@pytest.mark.parametrize(
    ("text", "level"),
    [
        ("B.Sc. Computer Science", "bachelor"),
        ("BSc in Physics", "bachelor"),
        ("Bachelor's degree", "bachelor"),
        ("Licență în Calculatoare", "bachelor"),
        ("Licenta, Facultatea", "bachelor"),
        ("B.Eng., Universitatea", "bachelor"),
        ("Diplomă de licență", "bachelor"),
        ("M.Sc. in Data Science", "master"),
        ("Master în Interacțiune", "master"),
        ("Masterat Inginerie Software", "master"),
        ("MBA, 2020", "master"),
        ("Ph.D. candidate", "doctorate"),
        ("PhD in Mathematics", "doctorate"),
        ("Doctorat în Informatică", "doctorate"),
        ("Diplomă de bacalaureat", "highschool"),
        ("High School Diploma", "highschool"),
    ],
)
def test_degree_positive(text, level):
    m = P.DEGREE.search(text)
    assert m and m.lastgroup == level


@pytest.mark.parametrize(
    "text",
    [
        "Mastering Python",                   # not a whole word
        "XMSc",                               # glued to another word
        "Bash scripting",
        "Phd2",
        "A.B.C. Systems",
    ],
)
def test_degree_negative(text):
    assert found(P.DEGREE, text) == []


# =========================================================================== 10. GPA

@pytest.mark.parametrize(
    ("text", "value", "scale"),
    [
        ("GPA: 3.8/4.0", "3.8", "4.0"),
        ("Media: 9,45", "9,45", None),
        ("media 8.90/10", "8.90", "10"),
        ("CGPA 3.65 / 4", "3.65", "4"),
        ("Media generală: 9.12", "9.12", None),
        ("Final grade = 10", "10", None),
        ("graduated with 9.45/10", "9.45", "10"),          # bare value with scale
        ("Nota finală: 9,80", "9,80", None),
    ],
)
def test_gpa_positive(text, value, scale):
    m = P.GPA.search(text)
    assert m, text
    assert (m.group("value"), m.group("scale")) == (value, scale)


@pytest.mark.parametrize(
    "text",
    [
        "9.45",                     # bare number without keyword or scale
        "Python 3.12",
        "version 2.5/3",            # scale 3 is not a grade scale
        "12/2020",                  # a date
        "social media manager",     # keyword without a number
    ],
)
def test_gpa_negative(text):
    assert found(P.GPA, text) == []


# =========================================================================== 11. LANGUAGE_LEVEL / MOTHER_TONGUE

@pytest.mark.parametrize(
    ("text", "language", "level"),
    [
        ("English – C1", "English", "C1"),
        ("French (B2)", "French", "B2"),
        ("German: A2", "German", "A2"),
        ("English | C1/C2", "English", "C1/C2"),
        ("Engleză – C1", "Engleză", "C1"),
        ("Franceză (B1)", "Franceză", "B1"),
        ("Italian - B2", "Italian", "B2"),
        ("Romanian: native", "Romanian", "native"),
        ("Spanish | fluent", "Spanish", "fluent"),
        ("English (level C1)", "English", "C1"),
        ("Germană - nivel mediu", "Germană", "mediu"),
        ("English: upper-intermediate", "English", "upper-intermediate"),
        ("English B2-C1", "English", "B2-C1"),
    ],
)
def test_language_level_positive(text, language, level):
    m = P.LANGUAGE_LEVEL.search(text)
    assert m, text
    assert (m.group("language"), m.group("level")) == (language, level)


def test_language_level_list_on_one_line():
    text = "Languages: English (C1); Italian - B2; Romanian: native"
    assert found(P.LANGUAGE_LEVEL, text, "language") == ["English", "Italian", "Romanian"]


@pytest.mark.parametrize(
    "text",
    [
        "English literature",            # no level
        "German company",
        "Englishman - C1",               # not a whole word
        "English - D1",                  # D1 is not a CEFR level
        "Java – C1",                     # not a human language
    ],
)
def test_language_level_negative(text):
    assert found(P.LANGUAGE_LEVEL, text) == []


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Limba maternă: română", "română"),
        ("Mother tongue: Romanian", "Romanian"),
        ("Native language - English", "English"),
        ("Mother tongues: German", "German"),
        ("Limbi materne: maghiară", "maghiară"),
    ],
)
def test_mother_tongue_positive(text, language):
    assert found(P.MOTHER_TONGUE, text, "language") == [language]


@pytest.mark.parametrize("text", ["Mother tongue:", "Limba maternă: Java", "my mother speaks English"])
def test_mother_tongue_negative(text):
    assert found(P.MOTHER_TONGUE, text) == []


# =========================================================================== 12. DOB

@pytest.mark.parametrize(
    ("text", "date"),
    [
        ("Date of birth: 14 March 1998", "14 March 1998"),
        ("Data nașterii: 05.07.2001", "05.07.2001"),
        ("Data nasterii: 23/11/1995", "23/11/1995"),
        ("Born 12 May 2001", "12 May 2001"),
        ("DOB: 2001-07-05", "2001-07-05"),
        ("Birth date | 01-02-1999", "01-02-1999"),
        ("Născută la 3 martie 2000", "3 martie 2000"),
        ("Data de naștere: 12 mai 2001", "12 mai 2001"),
    ],
)
def test_dob_positive(text, date):
    assert found(P.DOB, text, "date") == [date]


@pytest.mark.parametrize(
    "text",
    [
        "05.07.2001",                         # a date without the label
        "Date of birth: unknown",
        "adobe 05.07.2001",                   # "dob" inside a word
        "Date of birth: 32.13.2001",          # invalid day and month
    ],
)
def test_dob_negative(text):
    assert found(P.DOB, text) == []


# =========================================================================== 13. POSTAL_CODE / ADDRESS

@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("720229 Suceava, România", "720229"),
        ("Bd. Eroilor nr. 7, 400129 Cluj-Napoca", "400129"),
        ("Cod poștal: 720229", "720229"),
        ("cod postal 010011", "010011"),
        ("Postal code: 300223", "300223"),
        ("400129, Cluj-Napoca", "400129"),
    ],
)
def test_postal_code_positive(text, code):
    assert found(P.POSTAL_CODE, text, "code") == [code]


@pytest.mark.parametrize(
    "text",
    [
        "720229",                          # no context
        "0745123456 Suceava",              # 10 digits: a phone
        "1234567 Suceava",                 # 7 digits
        "720229 users",                    # lower-case word after: not a city
        "Cod poștal: 72022",               # 5 digits
    ],
)
def test_postal_code_negative(text):
    assert found(P.POSTAL_CODE, text) == []


@pytest.mark.parametrize(
    "text",
    [
        "Str. Universității nr. 13, bl. A2, ap. 4",
        "Bd. Eroilor nr. 7, 400129 Cluj-Napoca",
        "Strada Mihai Viteazu 22",
        "Calea Victoriei 10, București",
        "Șos. Pantelimon nr. 5",
        "221 Baker Street, London",
        "10 Downing St. London",
    ],
)
def test_address_positive(text):
    assert found(P.ADDRESS, text) == [text]


@pytest.mark.parametrize(
    "text",
    ["Street smart and creative", "Mainstream frameworks", "5 years in Calea"],
)
def test_address_negative(text):
    assert found(P.ADDRESS, text) == []


# =========================================================================== 14. DRIVING_LICENSE

@pytest.mark.parametrize(
    ("text", "categories"),
    [
        ("Driving licence: B", "B"),
        ("Permis de conducere categoria B, BE", "B, BE"),
        ("Driver's license - B and C", "B and C"),
        ("Permis auto: B", "B"),
        ("Driving license category B1/BE", "B1/BE"),
        ("Permis de conducere categoriile A, B și C", "A, B și C"),
    ],
)
def test_driving_license_positive(text, categories):
    assert found(P.DRIVING_LICENSE, text, "categories") == [categories]


@pytest.mark.parametrize(
    "text",
    [
        "Driving licence: yes",              # no category
        "Permis de conducere: a fost",       # lower-case "a" is a Romanian word, not category A
        "licence B",                          # no "driving"
        "Driving licence: BX",
    ],
)
def test_driving_license_negative(text):
    assert found(P.DRIVING_LICENSE, text) == []


# =========================================================================== 15. SKILLS_SPLIT

@pytest.mark.parametrize(
    ("text", "items"),
    [
        ("Python, Go, C#, C++, SQL", ["Python", "Go", "C#", "C++", "SQL"]),
        ("Docker • Kubernetes • AWS", ["Docker", "Kubernetes", "AWS"]),
        ("PostgreSQL / Redis, Node.js, .NET", ["PostgreSQL", "Redis", "Node.js", ".NET"]),
        ("Java; Spring Boot; Angular", ["Java", "Spring Boot", "Angular"]),
        ("Python · Pandas · PySpark", ["Python", "Pandas", "PySpark"]),
        ("CI/CD | Git", ["CI/CD", "Git"]),
        ("Java și Kotlin", ["Java", "Kotlin"]),
        ("React - Redux - TypeScript", ["React", "Redux", "TypeScript"]),
        ("ASP.NET Core, front-end", ["ASP.NET Core", "front-end"]),
    ],
)
def test_skills_split(text, items):
    assert [s for s in P.SKILLS_SPLIT.split(text) if s] == items


# =========================================================================== 16. YEARS_EXPERIENCE

@pytest.mark.parametrize(
    ("text", "years"),
    [
        ("Backend developer with 5+ years of experience", "5"),
        ("10 years experience in QA", "10"),
        ("3 ani de experiență", "3"),
        ("2.5 years of professional experience", "2.5"),
        ("7 yrs relevant experience", "7"),
    ],
)
def test_years_experience_positive(text, years):
    assert found(P.YEARS_EXPERIENCE, text, "years") == [years]


@pytest.mark.parametrize("text", ["5 years old", "experience of 5 years", "2019 years of experience"])
def test_years_experience_negative(text):
    assert found(P.YEARS_EXPERIENCE, text) == []
