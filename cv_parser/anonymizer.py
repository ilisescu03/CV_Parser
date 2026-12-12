"""Hide personal data (GDPR-friendly sharing of a CV).

`anonymize_text()` replaces personal data in the CV text with placeholders, using
the same regexes as the parser. `anonymize_result()` does the same for a parsed
result dict. Skills, experience and education stay, so the CV is still useful.
"""

from __future__ import annotations

import copy
import re

from cv_parser import patterns as P

PLACEHOLDERS = {
    "EMAIL": "[EMAIL]", "EMAIL_OBFUSCATED": "[EMAIL]", "URL": "[LINK]", "PHONE": "[PHONE]",
    "DOB": "[DATE OF BIRTH]", "ADDRESS": "[ADDRESS]", "POSTAL_CODE": "[POSTAL CODE]", "NAME": "[NAME]",
}


def name_regex(name: str | None) -> re.Pattern | None:
    """Two or more parts of `name` next to each other, in any order and case.

    "Ana-Maria Popescu" matches "Ana-Maria Popescu", "POPESCU Ana-Maria" and "Popescu Ana",
    but a single part on its own ("Liceul Mihai Eminescu" for a candidate called Mihai) is left alone.
    """
    if not name:
        return None
    parts = sorted({p for p in re.split(r"[ -]+", name) if len(p.rstrip(".")) >= 2}, key=len, reverse=True)
    if not parts:
        return None
    alt = "|".join(re.escape(p) for p in parts)
    return re.compile(rf"(?<![\w])(?:{alt})(?:[ -]+(?:{alt}|[{P.UPPER}]\.))*[ -]+(?:{alt})(?![\w])", re.I)


def find_personal_data(text: str, name: str | None) -> list[tuple[int, int, str]]:
    """Non-overlapping (start, end, kind) spans of personal data, sorted by position."""
    spans: list[tuple[int, int, str]] = []

    def add(start: int, end: int, kind: str) -> None:
        if start < end and all(end <= a or start >= b for a, b, _ in spans):
            spans.append((start, end, kind))

    for kind in ("EMAIL", "EMAIL_OBFUSCATED", "URL", "PHONE"):
        for m in P.PATTERNS[kind].regex.finditer(text):
            add(*m.span(), kind)
    for m in P.DOB.finditer(text):
        add(*m.span("date"), "DOB")                      # keep the label, hide the date
    for m in P.ADDRESS.finditer(text):
        add(*m.span(), "ADDRESS")
    for m in P.POSTAL_CODE.finditer(text):
        add(*m.span("code"), "POSTAL_CODE")
    if (regex := name_regex(name)) is not None:
        for m in regex.finditer(text):
            add(*m.span(), "NAME")
    return sorted(spans)


def anonymize_text(text: str, name: str | None) -> str:
    out, pos = [], 0
    for start, end, kind in find_personal_data(text, name):
        out.append(text[pos:start])
        out.append(PLACEHOLDERS[kind])
        pos = end
    out.append(text[pos:])
    return "".join(out)


def anonymize_result(data: dict) -> dict:
    """Return a copy of a CVResult dict with personal fields replaced."""
    data = copy.deepcopy(data)
    name = data.get("name")

    def mask(key: str, placeholder: str) -> None:
        value = data.get(key)
        if isinstance(value, list):
            data[key] = [placeholder for _ in value]
        elif value:
            data[key] = placeholder

    mask("name", "[NAME]")
    mask("emails", "[EMAIL]")
    mask("phones", "[PHONE]")
    mask("date_of_birth", "[DATE OF BIRTH]")
    mask("address", "[ADDRESS]")
    mask("postal_code", "[POSTAL CODE]")
    if isinstance(data.get("links"), dict):
        links = data["links"]
        for key in ("linkedin", "github", "website"):
            if links.get(key):
                links[key] = "[LINK]"
        links["other"] = ["[LINK]" for _ in links.get("other", [])]
    if "source" in data:
        suffix = str(data["source"]).rsplit(".", 1)[-1] if "." in str(data["source"]) else ""
        data["source"] = f"[FILE].{suffix}" if suffix else "[FILE]"

    # Free text can repeat personal data ("Contact John Carter at ...").
    if data.get("summary"):
        data["summary"] = anonymize_text(data["summary"], name)
    for job in data.get("experience", []):
        job["description"] = [anonymize_text(line, name) for line in job.get("description", [])]
    if isinstance(data.get("sections"), dict):
        data["sections"] = {k: anonymize_text(v, name) for k, v in data["sections"].items()}
    return data
