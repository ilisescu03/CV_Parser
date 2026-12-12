"""Completeness score and consistency checks for a parsed CV.

The score says how much of the information a recruiter usually needs was found.
The checks flag values that were extracted but look wrong, so a person knows
what to verify before relying on the result.
"""

from __future__ import annotations

from datetime import date

from cv_parser.models import CVResult, PartialDate

# Field -> weight. The weights add up to 100.
WEIGHTS = {
    "name": 15, "email": 15, "phone": 10, "experience": 15, "education": 15,
    "skills": 15, "languages": 5, "links": 5, "address": 5,
}
STATED_VS_DATES_TOLERANCE = 2.0   # years
MIN_AGE, MAX_AGE = 14, 100


def present_fields(result: CVResult) -> dict[str, bool]:
    links = result.links
    return {
        "name": bool(result.name),
        "email": bool(result.emails),
        "phone": bool(result.phones),
        "experience": bool(result.experience),
        "education": bool(result.education),
        "skills": bool(result.skills),
        "languages": bool(result.languages),
        "links": bool(links.linkedin or links.github or links.website),
        "address": bool(result.address or result.city or result.postal_code),
    }


def score(result: CVResult, today: date) -> None:
    """Fill result.completeness, result.missing and result.issues."""
    present = present_fields(result)
    result.completeness = sum(WEIGHTS[k] for k, ok in present.items() if ok)
    result.missing = [k for k, ok in present.items() if not ok]
    result.issues = check_consistency(result, today)


def check_consistency(result: CVResult, today: date) -> list[str]:
    issues: list[str] = []
    text = "\n".join(result.sections.values()).casefold()

    if result.name and result.name.casefold() not in text:
        issues.append(f"The name '{result.name}' was guessed from the email address; check it.")

    for phone in result.phones:
        if not phone.startswith("+"):
            issues.append(f"Phone number {phone} is not in a recognised national or international format.")

    if result.date_of_birth:
        dob = PartialDate(*map(int, result.date_of_birth.split("-")))
        age = today.year - dob.year - ((today.month, today.day) < (dob.month or 1, dob.day or 1))
        if not MIN_AGE <= age <= MAX_AGE:
            issues.append(f"Date of birth {result.date_of_birth} gives an unlikely age ({age}).")

    this_month = PartialDate(today.year, today.month)
    for job in result.experience:
        label = job.title or job.company or job.period.text
        p = job.period
        if not (job.title or job.company):
            issues.append(f"An experience entry ({p.text}) has no job title or company.")
        if p.start and p.end and p.end.month_index(as_end=True) < p.start.month_index():
            issues.append(f"'{label}' ends ({p.end.iso()}) before it starts ({p.start.iso()}).")
        if p.start and p.start.month_index() > this_month.month_index():
            issues.append(f"'{label}' starts in the future ({p.start.iso()}).")

    for school in result.education:
        if school.gpa:
            value = float(school.gpa)
            scale = float(school.gpa_scale.replace(",", ".")) if school.gpa_scale else 10.0
            if value > scale:
                issues.append(f"Grade {school.gpa} is higher than its scale ({school.gpa_scale or 10}).")

    # "5+ years" is a minimum, so only claiming MORE than the dates show is suspicious.
    stated, computed = result.stated_experience_years, result.total_experience_years
    if stated is not None and computed is not None and stated - computed >= STATED_VS_DATES_TOLERANCE:
        issues.append(f"The CV states {stated:g} years of experience but the job dates add up to only {computed:g}.")

    return issues
