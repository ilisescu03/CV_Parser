"""Field extraction: turn regex matches into clean, structured values.

Each `extract_*` function takes normalised text (or a section of it) and returns
plain values or model objects. `cv_parser.parser` combines them into a CVResult.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Callable

from cv_parser import patterns as P
from cv_parser.models import Education, Experience, Language, Links, PartialDate, Period

# =========================================================================== dates

_MONTHS = {
    "jan": 1, "ian": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "mai": 5, "jun": 6, "iun": 6,
    "jul": 7, "iul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "noi": 11, "dec": 12,
}
_MONTH_NAME_RE = re.compile(P.MONTH_NAME, re.X | re.I)
_NUM_DMY = re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$")
_NUM_YMD = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_NUM_MY = re.compile(r"^(\d{1,2})[./-](\d{4})$")
_NUM_YM = re.compile(r"^(\d{4})[./-](\d{2})$")
_YEAR_ONLY = re.compile(r"^(\d{4})$")
_YEAR_ANY = re.compile(r"(?<!\d)(\d{4})(?!\d)")
_DAY_ANY = re.compile(r"(?<!\d)(\d{1,2})(?!\d)")
_PRESENT_RE = re.compile(rf"^{P.PRESENT}$", re.X | re.I)


def parse_date(text: str) -> PartialDate | None:
    """Parse one date as matched by DATE_PART (or a bare year) into a PartialDate."""
    s = text.strip()
    for regex, order in ((_NUM_DMY, "dmy"), (_NUM_YMD, "ymd"), (_NUM_MY, "my"), (_NUM_YM, "ym"), (_YEAR_ONLY, "y")):
        m = regex.match(s)
        if not m:
            continue
        values = dict(zip(order, map(int, m.groups())))
        return _valid(values.get("y"), values.get("m"), values.get("d"))

    month_match = _MONTH_NAME_RE.search(s)
    year_match = _YEAR_ANY.search(s)
    if not (month_match and year_match):
        return None
    month = _MONTHS[month_match.group(0).lower()[:3]]
    without_year = s[:year_match.start()] + s[year_match.end():]
    day_match = _DAY_ANY.search(without_year)
    return _valid(int(year_match.group(1)), month, int(day_match.group(1)) if day_match else None)


def _valid(year: int | None, month: int | None, day: int | None) -> PartialDate | None:
    if year is None or not 1900 <= year <= 2099:
        return None
    if month is not None and not 1 <= month <= 12:
        return None
    if day is not None:
        try:
            date(year, month or 1, day)
        except ValueError:
            return None
    return PartialDate(year, month, day)


def parse_period(match: re.Match) -> Period:
    """Build a Period from a DATE_RANGE match."""
    start = parse_date(match.group("start"))
    end_text = match.group("end")
    if _PRESENT_RE.match(end_text.strip()):
        return Period(start, None, is_current=True, text=match.group(0))
    return Period(start, parse_date(end_text), text=match.group(0))


def total_experience_months(periods: list[Period], today: date) -> int:
    """Total months worked, with overlapping periods counted once."""
    spans = []
    for p in periods:
        if p.start is None or (p.end is None and not p.is_current):
            continue
        end = PartialDate.from_date(today) if p.is_current else p.end
        a, b = p.start.month_index(), end.month_index(as_end=True)
        if b >= a:
            spans.append((a, b))
    total, cur_start, cur_end = 0, None, None
    for a, b in sorted(spans):
        if cur_end is None or a > cur_end + 1:
            if cur_end is not None:
                total += cur_end - cur_start + 1
            cur_start, cur_end = a, b
        else:
            cur_end = max(cur_end, b)
    if cur_end is not None:
        total += cur_end - cur_start + 1
    return total


# =========================================================================== contact

def extract_emails(text: str, links: list[str] = ()) -> list[str]:
    found = [m.group(0) for m in P.EMAIL.finditer(text)]
    found += [deobfuscate_email(m.group(0)) for m in P.EMAIL_OBFUSCATED.finditer(text)]
    found += [link[7:].split("?")[0] for link in links if link.lower().startswith("mailto:")]
    return _dedupe_casefold([e.lower() for e in found if P.EMAIL.fullmatch(e)])


_OBF_AT = re.compile(r"[ ]*[\[({<][ ]*(?:at|arond|@)[ ]*[\])}>][ ]*|[ ]+(?:at|arond)[ ]+", re.I)
_OBF_DOT = re.compile(r"[ ]*[\[({<][ ]*(?:dot|punct)[ ]*[\])}>][ ]*|[ ]+(?:dot|punct)[ ]+", re.I)


def deobfuscate_email(text: str) -> str:
    """'radu.andrei [at] example [dot] com' -> 'radu.andrei@example.com'."""
    return _OBF_DOT.sub(".", _OBF_AT.sub("@", text, count=1)).lower()


_PHONE_EXT = re.compile(r"[ ]*(?:ext\.?|extension|int\.?|interior|x)[ ]*(\d{1,5})$", re.I)


def normalize_phone(text: str) -> str:
    """Return a phone number in E.164 form when possible: '0745.123.456' -> '+40745123456'."""
    ext = ""
    m = _PHONE_EXT.search(text)
    if m:
        ext, text = f" ext. {m.group(1)}", text[:m.start()]
    digits = re.sub(r"\D", "", text)
    if text.strip().startswith("+"):
        number = "+" + digits
    elif digits.startswith("00"):
        number = "+" + digits[2:]
    elif digits.startswith("0") and len(digits) == 10:      # Romanian national format
        number = "+40" + digits[1:]
    else:
        number = digits
    return number + ext


def extract_phones(text: str, links: list[str] = ()) -> list[str]:
    found = [m.group(0) for m in P.PHONE.finditer(text)]
    found += [link[4:] for link in links if link.lower().startswith("tel:")]
    return _dedupe_casefold([normalize_phone(p) for p in found])


_SOCIAL = re.compile(r"(?:facebook|twitter|x|instagram|gitlab|bitbucket|behance|dribbble|stackoverflow"
                     r"|medium|youtube|scholar\.google|researchgate|orcid)\.(?:com|org)", re.I)


def extract_links(text: str, links: list[str] = ()) -> Links:
    candidates = [m.group(0) for m in P.URL.finditer(text)]
    candidates += [link for link in links if link.lower().startswith(("http://", "https://", "www."))]

    result = Links()
    seen = set()
    for url in candidates:
        key = _url_key(url)
        if key in seen:
            continue
        seen.add(key)
        if (m := P.LINKEDIN.search(url)) and result.linkedin is None:
            result.linkedin = f"linkedin.com/in/{m.group('handle')}"
        elif (m := P.GITHUB.fullmatch(url.rstrip("/"))) and result.github is None:
            result.github = f"github.com/{m.group('handle')}"
        elif P.LINKEDIN.search(url) or P.GITHUB.search(url) or "github.com" in key or _SOCIAL.search(url):
            result.other.append(url)
        elif result.website is None:
            result.website = url
        else:
            result.other.append(url)
    return result


def _url_key(url: str) -> str:
    key = re.sub(r"^(?:https?://)?(?:www\.)?", "", url.strip(), flags=re.I)
    return key.rstrip("/").lower()


def extract_date_of_birth(text: str) -> str | None:
    m = P.DOB.search(text)
    if not m:
        return None
    parsed = parse_date(m.group("date"))
    return parsed.iso() if parsed else None


_CITY_AFTER_CODE = re.compile(rf"^[ ,]+(?P<city>[{P.UPPER}][{P.LOWER}]+(?:[- ][{P.UPPER}][{P.LOWER}]+)*)")


def extract_address(text: str) -> tuple[str | None, str | None, str | None]:
    """Return (address, postal_code, city)."""
    street = P.ADDRESS.search(text)
    code_match = P.POSTAL_CODE.search(text)
    code = code_match.group("code") if code_match else None
    city = None
    if code_match:
        city_match = _CITY_AFTER_CODE.match(text[code_match.end():])
        city = city_match.group("city") if city_match else None

    address = street.group(0).strip(" ,;") if street else None
    if address and code and code not in address:
        address = f"{address}, {code}" + (f" {city}" if city else "")
    return address, code, city


_LICENCE_SPLIT = re.compile(r"[ ]*(?:,|/|&|\band\b|\b[șs]i\b)[ ]*", re.I)


def extract_driving_license(text: str) -> list[str]:
    m = P.DRIVING_LICENSE.search(text)
    if not m:
        return []
    return _dedupe_casefold([c for c in _LICENCE_SPLIT.split(m.group("categories")) if c])


def extract_stated_experience(text: str) -> float | None:
    m = P.YEARS_EXPERIENCE.search(text)
    return float(m.group("years").replace(",", ".")) if m else None


# =========================================================================== name

NAME_SEARCH_LINES = 8


def extract_name(header_text: str, full_text: str, emails: list[str]) -> str | None:
    """Look for a name line near the top; fall back to the email's local part."""
    for text in (header_text, full_text):
        top = "\n".join([line for line in text.split("\n") if line.strip()][:NAME_SEARCH_LINES])
        m = P.NAME.search(top)
        if m:
            return tidy_name(m.group("name"))
    for email in emails:
        guess = _name_from_email(email)
        if guess:
            return guess
    return None


def tidy_name(name: str) -> str:
    """'Ana-Maria POPESCU' -> 'Ana-Maria Popescu' (ALL-CAPS words get normal capitalisation)."""
    def fix(word: str) -> str:
        if len(word) > 1 and word.isupper() and not word.endswith("."):
            return "-".join(part.capitalize() for part in word.split("-"))
        return word
    return " ".join(fix(w) for w in name.split())


_EMAIL_NAME = re.compile(r"^([a-z]{2,})[._-]([a-z]{2,})(?:[._-]([a-z]{2,}))?$")


def _name_from_email(email: str) -> str | None:
    m = _EMAIL_NAME.match(email.split("@")[0].split("+")[0])
    return " ".join(part.capitalize() for part in m.groups() if part) if m else None


# =========================================================================== entries (experience / education)

_BULLET = re.compile(r"^[ ]*(?:[-•*▪◦·–—>]|\d{1,2}[.)])[ ]+")
_EMPTY_BRACKETS = re.compile(r"\([ ,;|–—-]*\)|\[[ ,;|–—-]*\]")
_SEP_RUN = re.compile(r"(?:[ ]*[,;|–—][ ]*){2,}")
_EDGE_SEPS = " ,;:|–—-@"


@dataclass
class _Entry:
    period: Period
    head: str                          # text of the dated line without the dates
    prev: str | None                   # line before (or after) used as part of the heading
    lines: list[str] = field(default_factory=list)          # every line of the entry
    description: list[str] = field(default_factory=list)


def clean_fragment(text: str) -> str:
    text = _EMPTY_BRACKETS.sub("", text)
    text = _SEP_RUN.sub(", ", text)
    return re.sub(r"[ ]{2,}", " ", text).strip(_EDGE_SEPS + " ")


def strip_bullet(line: str) -> str:
    return _BULLET.sub("", line).strip()


def _is_heading_candidate(line: str) -> bool:
    s = line.strip()
    return bool(s) and not _BULLET.match(s) and len(s.split()) <= 10 and len(s) <= 100 \
        and not s.endswith(":") and not P.DATE_RANGE.search(s)


def split_entries(
    lines: list[str],
    needs_more: Callable[[str], bool],
    remove: tuple[re.Pattern, ...] = (),
) -> list[_Entry]:
    """Split a section into entries anchored on lines that contain a date range.

    For each dated line, the dates (and anything matched by `remove`) are cut out;
    what is left is the entry heading. If `needs_more(heading)` says it is incomplete,
    the nearest non-blank line before it is added (or, when the section puts dates
    first, the line after it). Lines up to the next entry are its description.
    """
    dated = [(i, m) for i, line in enumerate(lines) if (m := P.DATE_RANGE.search(line))]
    if not dated:
        return []

    def neighbour(i: int, step: int, floor: int, ceiling: int) -> int | None:
        j = i + step
        while floor < j < ceiling and not lines[j].strip():
            j += step
        return j if floor < j < ceiling and _is_heading_candidate(lines[j]) else None

    def head_of(i: int, m: re.Match) -> str:
        text = lines[i][:m.start()] + " | " + lines[i][m.end():]
        for regex in remove:
            text = regex.sub(" | ", text)
        return clean_fragment(text)

    # Dates-first layout ("2019 – 2021" then "Title, Company"): the first entry has
    # no usable heading on its own line or before it.
    first_i, first_m = dated[0]
    dates_first = not head_of(first_i, first_m) and neighbour(first_i, -1, -1, first_i) is None

    entries: list[_Entry] = []
    starts: list[int] = []
    used_after: list[int | None] = []
    for k, (i, m) in enumerate(dated):
        head = head_of(i, m)
        prev_idx = None
        if needs_more(head):
            if dates_first:
                nxt = dated[k + 1][0] if k + 1 < len(dated) else len(lines)
                prev_idx = neighbour(i, +1, i, nxt)
            else:
                floor = dated[k - 1][0] if k else -1
                prev_idx = neighbour(i, -1, floor, i)
        entries.append(_Entry(parse_period(m), head, lines[prev_idx].strip() if prev_idx is not None else None))
        starts.append(prev_idx if (prev_idx is not None and prev_idx < i) else i)
        used_after.append(prev_idx if (prev_idx is not None and prev_idx > i) else None)

    for k, entry in enumerate(entries):
        i = dated[k][0]
        end = starts[k + 1] if k + 1 < len(entries) else len(lines)
        body = [j for j in range(i + 1, end) if j != used_after[k]]
        entry.lines = [lines[j] for j in range(starts[k], end) if lines[j].strip()]
        entry.description = [strip_bullet(lines[j]) for j in body if lines[j].strip()]
    return entries


# =========================================================================== experience

_TITLE_COMPANY_SEPS = (
    re.compile(r"[ ]+(?:at|la)[ ]+|[ ]*@[ ]*", re.I),
    re.compile(r"[ ]*\|[ ]*"),
    re.compile(r"[ ]+[–—-][ ]+"),
    re.compile(r",[ ]+"),
)


def split_title_company(text: str) -> tuple[str | None, str | None]:
    """'Senior Engineer at Acme Ltd.' -> ('Senior Engineer', 'Acme Ltd.'); handles 'Company | Title' too."""
    text = text.strip()
    if not text:
        return None, None
    for sep in _TITLE_COMPANY_SEPS:
        parts = sep.split(text, maxsplit=1)
        if len(parts) == 2 and all(p.strip(_EDGE_SEPS) for p in parts):
            first, second = (p.strip(_EDGE_SEPS + " ") for p in parts)
            if _looks_like_company(first) and not _looks_like_company(second) \
                    or P.JOB_TITLE_HINT.search(second) and not P.JOB_TITLE_HINT.search(first):
                first, second = second, first
            return first, second
    return text.strip(_EDGE_SEPS + " "), None


def _looks_like_company(text: str) -> bool:
    return bool(P.COMPANY_HINT.search(text)) and not P.JOB_TITLE_HINT.search(text)


def extract_experience(lines: list[str], today: date) -> list[Experience]:
    def needs_more(head: str) -> bool:
        return split_title_company(head)[1] is None

    result = []
    for entry in split_entries(lines, needs_more):
        title, company = split_title_company(entry.head)
        if entry.prev:
            other_title, other_company = split_title_company(entry.prev)
            if other_company:                       # previous line has both parts
                title, company = other_title, other_company
            elif title is None:
                title = other_title
            elif _looks_like_company(entry.prev) and not _looks_like_company(title):
                company = other_title               # "Acme SRL" above "Developer, 2019-2021"
            else:
                title, company = other_title, title  # "Developer" above "Acme SRL — 2019-2021"
        result.append(Experience(title=title, company=company, period=entry.period,
                                 months=entry.period.months(today), description=entry.description))
    return result


# =========================================================================== education

_FIELD_AFTER_DEGREE = re.compile(r"^[ ]*(?:(?:of|in|în|de|la)[ ]+)?(?:(?:science|arts)[ ]+(?:in|of)[ ]+)?"
                                 r"(?P<field>[^,|–—()]+)", re.I)
# Words after a degree that describe its status, not the field of study.
_NOT_A_FIELD = re.compile(r"^(?:candidate|student|in[ ]progress|ongoing|degree|diploma|programme?|program|"
                          r"[îi]n[ ]curs|absolvent|graduate)\b", re.I)
_SEGMENT_SPLIT = re.compile(r"[ ]*(?:,|\||[ ][–—-][ ]|[–—])[ ]*")


def extract_education(lines: list[str]) -> list[Education]:
    def needs_more(head: str) -> bool:
        return not (P.DEGREE.search(head) or P.INSTITUTION.search(head))

    result = []
    for entry in split_entries(lines, needs_more, remove=(P.GPA,)):
        text = ", ".join(t for t in (entry.prev, entry.head) if t)
        degree_match = P.DEGREE.search(text)
        degree = degree_match.group(0) if degree_match else None
        level = degree_match.lastgroup if degree_match else None

        field_of_study = None
        if degree_match:
            fm = _FIELD_AFTER_DEGREE.match(text[degree_match.end():])
            candidate = fm.group("field").strip(_EDGE_SEPS + " ") if fm else ""
            if candidate and not (P.INSTITUTION.search(candidate) or P.JOB_TITLE_HINT.search(candidate)
                                  or _NOT_A_FIELD.match(candidate)):
                field_of_study = candidate

        segments = [s for s in _SEGMENT_SPLIT.split(text) if s.strip()]
        institution = next((s.strip() for s in segments if P.INSTITUTION.search(s)), None)
        if level is None and institution and re.search(r"liceu|high[ ]school|lyceum|colegiul", institution, re.I):
            level = "highschool"

        gpa_match = P.GPA.search("\n".join(entry.lines))
        result.append(Education(
            institution=institution, degree=degree, degree_level=level, field_of_study=field_of_study,
            period=entry.period,
            gpa=gpa_match.group("value").replace(",", ".") if gpa_match else None,
            gpa_scale=gpa_match.group("scale") if gpa_match else None,
        ))
    return result


# =========================================================================== skills

SKILLS_FILE = Path(__file__).resolve().parent / "data" / "skills.txt"
MAX_SKILL_LENGTH = 40


@lru_cache(maxsize=1)
def load_skill_dictionary() -> tuple[tuple[str, ...], re.Pattern, re.Pattern]:
    """Read skills.txt. A leading '=' marks a skill matched case-sensitively (Go, R, Express...)."""
    exact, loose = [], []
    for raw in SKILLS_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        (exact if line.startswith("=") else loose).append(line.lstrip("="))
    names = tuple(exact + loose)

    def compile_(items: list[str], flags: int) -> re.Pattern:
        alts = "|".join(re.escape(s) for s in sorted(items, key=len, reverse=True))
        # Skill boundaries: not glued to letters, digits, "+", "#" or a ".x" continuation,
        # so "C" does not match in "C++" or "C1", and ".NET" not inside "ASP.NET".
        return re.compile(rf"(?<![\w+#.])(?:{alts})(?![\w+#]|\.\w)", flags)

    return names, compile_(exact, 0), compile_(loose, re.I)


def extract_skills(section_lines: list[str], full_text: str) -> list[str]:
    names, exact_re, loose_re = load_skill_dictionary()
    canonical = {n.casefold(): n for n in names}

    declared = []
    for line in section_lines:
        for item in P.SKILLS_SPLIT.split(strip_bullet(line)):
            item = item.strip(" :").rstrip(".")      # keep the leading dot of ".NET"
            if 1 <= len(item) <= MAX_SKILL_LENGTH:
                declared.append(canonical.get(item.casefold(), item))

    mentioned = [skill for _, _, skill in find_skill_mentions(full_text)]
    return _dedupe_casefold(declared + mentioned)


def find_skill_mentions(text: str) -> list[tuple[int, int, str]]:
    """(start, end, canonical name) of every dictionary skill in `text`, in text order."""
    names, exact_re, loose_re = load_skill_dictionary()
    canonical = {n.casefold(): n for n in names}
    found = [(m.start(), m.end(), canonical[m.group(0).casefold()])
             for regex in (exact_re, loose_re) for m in regex.finditer(text)]
    return sorted(found)


# =========================================================================== languages

_LANGUAGE_RO_TO_EN = {
    "engleza": "English", "franceza": "French", "germana": "German", "spaniola": "Spanish",
    "italiana": "Italian", "romana": "Romanian", "rusa": "Russian", "portugheza": "Portuguese",
    "chineza": "Chinese", "japoneza": "Japanese", "coreeana": "Korean", "araba": "Arabic",
    "maghiara": "Hungarian", "ucraineana": "Ukrainian", "poloneza": "Polish", "olandeza": "Dutch",
    "suedeza": "Swedish", "norvegiana": "Norwegian", "daneza": "Danish", "finlandeza": "Finnish",
    "turca": "Turkish", "greaca": "Greek", "ceha": "Czech", "bulgara": "Bulgarian", "sarba": "Serbian",
    "croata": "Croatian", "ebraica": "Hebrew", "latina": "Latin",
}
_LEVEL_WORDS = {
    "native": "native", "mother tongue": "native", "bilingual": "native", "nativ": "native",
    "nativa": "native", "materna": "native", "fluent": "fluent", "proficient": "proficient",
    "advanced": "advanced", "avansat": "advanced", "upper-intermediate": "upper-intermediate",
    "upper intermediate": "upper-intermediate", "intermediate": "intermediate", "intermediar": "intermediate",
    "mediu": "intermediate", "conversational": "conversational", "elementary": "elementary",
    "basic": "basic", "beginner": "beginner", "incepator": "beginner", "bun": "good",
    "foarte bun": "very good", "working knowledge": "working knowledge",
}


def canonical_language(name: str) -> str:
    key = _ascii(name).lower()
    return _LANGUAGE_RO_TO_EN.get(key, name[:1].upper() + name[1:].lower())


def canonical_level(level: str) -> str:
    level = re.sub(r"[ ]+", " ", level.strip())
    if re.fullmatch(r"[ABCabc][12](?:[ ]*[/–-][ ]*[ABCabc][12])?", level):
        return re.sub(r"[ ]*([/–-])[ ]*", r"\1", level.upper()).replace("–", "-")
    return _LEVEL_WORDS.get(_ascii(level).lower(), level.lower())


def extract_languages(text: str) -> list[Language]:
    found: dict[str, Language] = {}
    for m in P.MOTHER_TONGUE.finditer(text):
        lang = canonical_language(m.group("language"))
        found.setdefault(lang, Language(lang, "native"))
    for m in P.LANGUAGE_LEVEL.finditer(text):
        lang = canonical_language(m.group("language"))
        found.setdefault(lang, Language(lang, canonical_level(m.group("level"))))
    return list(found.values())


# =========================================================================== simple lists

def extract_list(lines: list[str]) -> list[str]:
    return _dedupe_casefold([strip_bullet(line) for line in lines if strip_bullet(line)])


def extract_summary(lines: list[str]) -> str | None:
    text = " ".join(strip_bullet(line) for line in lines if line.strip())
    return text or None


# =========================================================================== helpers

def _dedupe_casefold(items: list[str]) -> list[str]:
    seen, out = set(), []
    for item in items:
        key = item.casefold()
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _ascii(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
