"""Compare a CV with a job description, using the same regexes as the CV parser.

From the job text it extracts the required and optional skills (skill dictionary),
the years of experience (YEARS_EXPERIENCE), the degree (DEGREE) and the languages
(LANGUAGE_LEVEL), then checks each against the parsed CV.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from cv_parser import fields as F
from cv_parser import patterns as P
from cv_parser.models import CVResult
from cv_parser.normalizer import normalize

DEGREE_RANK = {"highschool": 1, "bachelor": 2, "master": 3, "doctorate": 4}
CEFR_RANK = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6}
WORD_RANK = {
    "beginner": 1, "basic": 1, "elementary": 2, "conversational": 3, "intermediate": 3, "good": 4,
    "upper-intermediate": 4, "working knowledge": 3, "very good": 5, "advanced": 5, "proficient": 5,
    "fluent": 5, "native": 6,
}
# Share of the overall score for each criterion (re-weighted when the job doesn't ask for one).
CRITERIA_WEIGHTS = {"skills": 0.6, "experience": 0.15, "degree": 0.1, "languages": 0.15}

_LANGUAGE_NAME = re.compile(P.LANGUAGE_NAMES, re.X | re.I)
# Text between two skills that makes them alternatives: "FastAPI or Django", "Java sau Kotlin", "AWS/Azure".
_ALTERNATIVE = re.compile(r"^[ ]*(?:or|sau|ori|/|either)[ ]*$", re.I)


@dataclass
class JobMatch:
    required_skills: list[str] = field(default_factory=list)
    optional_skills: list[str] = field(default_factory=list)
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    matched_optional: list[str] = field(default_factory=list)
    required_years: float | None = None
    candidate_years: float | None = None
    required_degree: str | None = None
    candidate_degree: str | None = None
    required_languages: list[dict] = field(default_factory=list)
    language_gaps: list[str] = field(default_factory=list)
    criteria: dict[str, int] = field(default_factory=dict)   # criterion -> % met
    score: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def level_rank(level: str | None) -> int:
    """'C1' -> 5, 'C1/C2' -> 6 (the higher one), 'fluent' -> 5, None/unknown -> 0."""
    if not level:
        return 0
    ranks = [CEFR_RANK[c] for c in re.findall(r"[ABC][12]", level.upper())]
    return max(ranks) if ranks else WORD_RANK.get(level.lower(), 0)


def split_required_optional(job_text: str) -> tuple[str, str]:
    """Text from a NICE_TO_HAVE marker to the end of its paragraph is optional."""
    required, optional, in_optional = [], [], False
    for line in job_text.split("\n"):
        if not line.strip():
            in_optional = False
        m = P.NICE_TO_HAVE.search(line)
        if m:
            required.append(line[:m.start()])
            optional.append(line[m.start():])
            in_optional = True
        elif in_optional:
            optional.append(line)
        else:
            required.append(line)
    return "\n".join(required), "\n".join(optional)


def skill_requirements(text: str) -> list[list[str]]:
    """Skills asked for in `text`, as groups of alternatives: [['Python'], ['FastAPI', 'Django'], ...]."""
    groups: list[list[str]] = []
    prev_end = None
    for start, end, skill in F.find_skill_mentions(text):
        if groups and prev_end is not None and _ALTERNATIVE.match(text[prev_end:start]):
            if skill not in groups[-1]:
                groups[-1].append(skill)
        elif not any(skill in g for g in groups):
            groups.append([skill])
        prev_end = end
    return groups


def _label(group: list[str]) -> str:
    return " / ".join(group)


def match_job(cv: CVResult, job_text: str) -> JobMatch:
    job_text = normalize(job_text)
    required_text, optional_text = split_required_optional(job_text)
    m = JobMatch()

    # Skills: each requirement is a group of alternatives, met when the CV has any of them.
    have = {s.casefold() for s in cv.skills}
    required = skill_requirements(required_text)
    required_flat = {s.casefold() for g in required for s in g}
    optional = [g for g in skill_requirements(optional_text) if not any(s.casefold() in required_flat for s in g)]
    m.required_skills = [_label(g) for g in required]
    m.optional_skills = [_label(g) for g in optional]
    for g in required:
        hits = [s for s in g if s.casefold() in have]
        (m.matched_skills if hits else m.missing_skills).append(", ".join(hits) if hits else _label(g))
    m.matched_optional = [s for g in optional for s in g if s.casefold() in have]
    if required:
        m.criteria["skills"] = round(100 * (len(required) - len(m.missing_skills)) / len(required))

    # Years of experience
    years = P.YEARS_EXPERIENCE.search(required_text)
    m.candidate_years = cv.total_experience_years if cv.total_experience_years is not None else cv.stated_experience_years
    if years:
        m.required_years = float(years.group("years").replace(",", "."))
        have_years = m.candidate_years or 0.0
        m.criteria["experience"] = min(100, round(100 * have_years / m.required_years)) if m.required_years else 100

    # Degree
    degree = P.DEGREE.search(required_text)
    levels = [e.degree_level for e in cv.education if e.degree_level]
    m.candidate_degree = max(levels, key=DEGREE_RANK.get) if levels else None
    if degree:
        m.required_degree = degree.lastgroup
        ok = DEGREE_RANK.get(m.candidate_degree or "", 0) >= DEGREE_RANK[m.required_degree]
        m.criteria["degree"] = 100 if ok else 0

    # Languages: "English B2" with a level, or just "English"
    cv_levels = {lang.language: lang.level for lang in cv.languages}
    required: dict[str, str | None] = {}
    for lm in P.LANGUAGE_LEVEL.finditer(required_text):
        required[F.canonical_language(lm.group("language"))] = F.canonical_level(lm.group("level"))
    for lm in _LANGUAGE_NAME.finditer(required_text):
        required.setdefault(F.canonical_language(lm.group(0)), None)
    for lang, level in required.items():
        m.required_languages.append({"language": lang, "level": level})
        if lang not in cv_levels:
            m.language_gaps.append(f"{lang} not listed in the CV")
        elif level and level_rank(cv_levels[lang]) < level_rank(level):
            m.language_gaps.append(f"{lang}: needs {level}, CV says {cv_levels[lang]}")
    if required:
        m.criteria["languages"] = round(100 * (len(required) - len(m.language_gaps)) / len(required))

    weights = {k: w for k, w in CRITERIA_WEIGHTS.items() if k in m.criteria}
    if weights:
        m.score = round(sum(m.criteria[k] * w for k, w in weights.items()) / sum(weights.values()))
    return m
