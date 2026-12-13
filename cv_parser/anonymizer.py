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
    """Two or more parts of `name` next to each other, in any order and case, or one
    part written as a citation with an initial.

    "Ana-Maria Popescu" matches "Ana-Maria Popescu", "POPESCU Ana-Maria", "Popescu Ana",
    "Popescu A." and "Popescu, A.", but a single part on its own ("Liceul Mihai Eminescu"
    for a candidate called Mihai) is left alone.
    """
    if not name:
        return None
    parts = sorted({p for p in re.split(r"[ -]+", name) if len(p.rstrip(".")) >= 2}, key=len, reverse=True)
    if not parts:
        return None
    alt = "|".join(re.escape(p) for p in parts)
    long_alt = "|".join(re.escape(p) for p in parts if len(p) >= 3) or alt
    initial = rf"(?-i:[{P.UPPER}])\."
    return re.compile(rf"""(?<![\w])(?:
        (?:{alt})(?:[ -]+(?:{alt}|{initial}))*[ -]+(?:{alt})       # Ana-Maria Popescu · POPESCU Ana
      | (?:{long_alt}),?[ ]+{initial}(?:[ ]?{initial})*         # Popescu A. · Popescu, A.M.
      | {initial}(?:[ ]?{initial})*[ ]+(?:{long_alt})           # A. Popescu
    )(?![\w])""", re.I | re.X)


# Any http(s) address, even glued to the word before it ("Linkshttps://...").
_SCHEME_URL = re.compile(r"https?://[^\s<>\"']+", re.I)


def link_regex(links: list[str]) -> re.Pattern | None:
    """The links the parser found, as written in the text with or without "https://"
    and "www." ("janedoe.dev" in a contact block is a personal link too)."""
    keys = {re.sub(r"^(?:https?://)?(?:www\.)?", "", u.strip(), flags=re.I).rstrip("/") for u in links}
    keys = sorted((k for k in keys if "." in k), key=len, reverse=True)
    if not keys:
        return None
    alt = "|".join(re.escape(k) for k in keys)
    return re.compile(rf"(?<![\w.-])(?:https?://)?(?:www\.)?(?:{alt})/?(?![\w-])", re.I)


def link_values(links) -> list[str]:
    """Every URL of a Links object or its dict form."""
    if links is None:
        return []
    if not isinstance(links, dict):
        links = links.to_dict() if hasattr(links, "to_dict") else vars(links)
    values = [links.get(k) for k in ("linkedin", "github", "website")] + list(links.get("other") or [])
    return [v for v in values if v and v != "[LINK]"]


def find_personal_data(text: str, name: str | None, links: list[str] = ()) -> list[tuple[int, int, str]]:
    """Non-overlapping (start, end, kind) spans of personal data, sorted by position."""
    spans: list[tuple[int, int, str]] = []

    def add(start: int, end: int, kind: str) -> None:
        if start < end and all(end <= a or start >= b for a, b, _ in spans):
            spans.append((start, end, kind))

    for kind in ("EMAIL", "EMAIL_OBFUSCATED", "URL", "PHONE"):
        for m in P.PATTERNS[kind].regex.finditer(text):
            add(*m.span(), kind)
    for m in _SCHEME_URL.finditer(text):
        add(*m.span(), "URL")
    if (regex := link_regex(list(links))) is not None:
        for m in regex.finditer(text):
            add(*m.span(), "URL")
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


def anonymize_text(text: str, name: str | None, links: list[str] = ()) -> str:
    out, pos = [], 0
    for start, end, kind in find_personal_data(text, name, links):
        out.append(text[pos:start])
        out.append(PLACEHOLDERS[kind])
        pos = end
    out.append(text[pos:])
    return "".join(out)


def anonymize_result(data: dict) -> dict:
    """Return a copy of a CVResult dict with personal fields replaced."""
    data = copy.deepcopy(data)
    name = data.get("name")
    links_found = link_values(data.get("links"))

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
        data["summary"] = anonymize_text(data["summary"], name, links_found)
    for job in data.get("experience", []):
        job["description"] = [anonymize_text(line, name, links_found) for line in job.get("description", [])]
    if isinstance(data.get("sections"), dict):
        data["sections"] = {k: anonymize_text(v, name, links_found) for k, v in data["sections"].items()}
    return data
