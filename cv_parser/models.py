"""Dataclasses describing a parsed CV."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date


@dataclass(frozen=True, order=True)
class PartialDate:
    """A date where the month and day may be unknown ("2019", "2019-03", "2019-03-14")."""

    year: int
    month: int | None = None
    day: int | None = None

    def iso(self) -> str:
        if self.month is None:
            return f"{self.year:04d}"
        if self.day is None:
            return f"{self.year:04d}-{self.month:02d}"
        return f"{self.year:04d}-{self.month:02d}-{self.day:02d}"

    def month_index(self, *, as_end: bool = False) -> int:
        """Months since year 0. A year-only date counts as January, or December when it ends a period."""
        month = self.month if self.month is not None else (12 if as_end else 1)
        return self.year * 12 + month - 1

    @classmethod
    def from_date(cls, d: date) -> PartialDate:
        return cls(d.year, d.month, d.day)


@dataclass
class Period:
    start: PartialDate | None
    end: PartialDate | None          # None with is_current=True means "present"
    is_current: bool = False
    text: str = ""

    def months(self, today: date) -> int | None:
        """Length in whole months, counting both the first and the last month."""
        if self.start is None:
            return None
        end = PartialDate.from_date(today) if self.is_current else self.end
        if end is None:
            return None
        n = end.month_index(as_end=True) - self.start.month_index() + 1
        return n if n > 0 else None

    def to_dict(self) -> dict:
        return {
            "start": self.start.iso() if self.start else None,
            "end": "present" if self.is_current else (self.end.iso() if self.end else None),
        }


@dataclass
class Experience:
    title: str | None
    company: str | None
    period: Period
    months: int | None = None
    description: list[str] = field(default_factory=list)
    kind: str = "work"               # "work" or "volunteering"

    def to_dict(self) -> dict:
        return {"title": self.title, "company": self.company, **self.period.to_dict(),
                "months": self.months, "kind": self.kind, "description": self.description}


@dataclass
class Education:
    institution: str | None
    degree: str | None               # as written: "B.Sc.", "Licență"...
    degree_level: str | None         # bachelor / master / doctorate / highschool
    field_of_study: str | None
    period: Period | None
    gpa: str | None = None
    gpa_scale: str | None = None

    def to_dict(self) -> dict:
        period = self.period.to_dict() if self.period else {"start": None, "end": None}
        return {"institution": self.institution, "degree": self.degree, "degree_level": self.degree_level,
                "field_of_study": self.field_of_study, **period, "gpa": self.gpa, "gpa_scale": self.gpa_scale}


@dataclass
class Language:
    language: str
    level: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Links:
    linkedin: str | None = None
    github: str | None = None
    website: str | None = None
    other: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class CVResult:
    source: str
    format: str
    name: str | None = None
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    links: Links = field(default_factory=Links)
    date_of_birth: str | None = None
    address: str | None = None
    postal_code: str | None = None
    city: str | None = None
    driving_license: list[str] = field(default_factory=list)
    summary: str | None = None
    experience: list[Experience] = field(default_factory=list)
    education: list[Education] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    languages: list[Language] = field(default_factory=list)
    certifications: list[str] = field(default_factory=list)
    total_experience_years: float | None = None
    stated_experience_years: float | None = None
    completeness: int | None = None          # 0-100, see scoring.py
    missing: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    sections: dict[str, str] = field(default_factory=dict)
    job_match: dict | None = None            # set when compared with a job description

    def to_dict(self, *, include_sections: bool = False) -> dict:
        data = {
            "source": self.source,
            "format": self.format,
            "name": self.name,
            "emails": self.emails,
            "phones": self.phones,
            "links": self.links.to_dict(),
            "date_of_birth": self.date_of_birth,
            "address": self.address,
            "postal_code": self.postal_code,
            "city": self.city,
            "driving_license": self.driving_license,
            "summary": self.summary,
            "experience": [e.to_dict() for e in self.experience],
            "education": [e.to_dict() for e in self.education],
            "skills": self.skills,
            "languages": [lang.to_dict() for lang in self.languages],
            "certifications": self.certifications,
            "total_experience_years": self.total_experience_years,
            "stated_experience_years": self.stated_experience_years,
            "completeness": self.completeness,
            "missing": self.missing,
            "issues": self.issues,
            "warnings": self.warnings,
        }
        if self.job_match is not None:
            data["job_match"] = self.job_match
        if include_sections:
            data["sections"] = self.sections
        return data
