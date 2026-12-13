"""Top-level API: parse a CV file (or text) into a CVResult."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from cv_parser import fields as F
from cv_parser.extractors import ExtractedDocument, extract
from cv_parser.models import CVResult
from cv_parser.normalizer import normalize
from cv_parser.scoring import score
from cv_parser.sectioner import HEADER_KEY, split_sections


def parse_file(path: str | Path, *, today: date | None = None) -> CVResult:
    """Read a CV file and extract everything. Raises ExtractionError for unreadable files."""
    return parse_document(extract(path), today=today)


def parse_document(doc: ExtractedDocument, *, today: date | None = None, source: str | None = None) -> CVResult:
    """Parse an already extracted document (used by the web interface, which keeps the text)."""
    result = parse_text(doc.text, links=doc.links, today=today, source=source or str(doc.path), fmt=doc.format)
    result.warnings[:0] = doc.warnings
    return result


def parse_text(
    text: str,
    *,
    links: list[str] = (),
    today: date | None = None,
    source: str = "<text>",
    fmt: str = "txt",
) -> CVResult:
    today = today or date.today()
    text = normalize(text)
    result = CVResult(source=source, format=fmt)
    if not text:
        result.warnings.append("No text found in the document.")
        score(result, today)
        return result

    sections = split_sections(text)

    def lines(key: str) -> list[str]:
        return sections[key].lines if key in sections else []

    def section_or_all(key: str) -> str:
        return sections[key].text if key in sections else text

    # Contact details can be anywhere (header, a "Contact" section, the footer...).
    result.emails = F.extract_emails(text, links)
    result.phones = F.extract_phones(text, links)
    contact_text = "\n".join(sections[k].text for k in (HEADER_KEY, "contact") if k in sections)
    result.links = F.extract_links(text, links, contact_text)
    result.date_of_birth = F.extract_date_of_birth(text)
    result.address, result.postal_code, result.city = F.extract_address(text)
    result.driving_license = F.extract_driving_license(text)
    result.name = F.extract_name(sections[HEADER_KEY].text if HEADER_KEY in sections else "", text, result.emails)

    result.summary = F.extract_summary(lines("summary"))
    result.experience = (F.extract_experience(lines("experience"), today)
                         + F.extract_experience(lines("volunteering"), today, kind="volunteering"))
    result.education = F.extract_education(lines("education"))
    result.skills = F.extract_skills(lines("skills"), text)
    result.languages = F.extract_languages(section_or_all("languages"))
    result.certifications = F.extract_list(lines("certifications"))

    # Volunteering is listed with the jobs but not counted as years of work experience.
    work = [e for e in result.experience if e.kind == "work"]
    months = F.total_experience_months([e.period for e in work], today)
    result.total_experience_years = round(months / 12, 1) if work else None
    result.stated_experience_years = F.extract_stated_experience(text)

    result.sections = {key: section.text for key, section in sections.items()}
    score(result, today)
    return result
