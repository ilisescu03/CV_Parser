"""Output formatters (console table, JSON, CSV) and regex highlighting of the CV text."""

from __future__ import annotations

import csv
import io
import json
from typing import Iterable

from cv_parser import patterns as P

# =========================================================================== field selection

# Keys of CVResult.to_dict() that a user can ask for with --fields.
FIELDS = (
    "name", "emails", "phones", "links", "date_of_birth", "address", "postal_code", "city",
    "driving_license", "summary", "experience", "education", "skills", "languages",
    "certifications", "total_experience_years", "stated_experience_years", "completeness", "missing", "issues",
)
FIELD_ALIASES = {
    "email": "emails", "mail": "emails", "phone": "phones", "tel": "phones", "link": "links",
    "linkedin": "links", "github": "links", "website": "links", "dob": "date_of_birth",
    "birth": "date_of_birth", "birthday": "date_of_birth", "postal": "postal_code", "zip": "postal_code",
    "license": "driving_license", "licence": "driving_license", "permis": "driving_license",
    "jobs": "experience", "job": "experience", "work": "experience", "school": "education",
    "studies": "education", "skill": "skills", "language": "languages", "lang": "languages",
    "certs": "certifications", "certification": "certifications", "years": "total_experience_years",
    "total": "total_experience_years", "stated": "stated_experience_years", "score": "completeness",
    "complete": "completeness", "checks": "issues",
}
ALWAYS_KEPT = ("source", "format", "warnings", "job_match")


def resolve_fields(spec: str | Iterable[str] | None) -> list[str] | None:
    """'email, phone,skills' -> ['emails', 'phones', 'skills']. Raises ValueError for unknown names."""
    if spec is None:
        return None
    names = spec.split(",") if isinstance(spec, str) else list(spec)
    resolved, unknown = [], []
    for raw in names:
        name = raw.strip().lower().replace("-", "_")
        if not name:
            continue
        name = FIELD_ALIASES.get(name, name)
        if name in FIELDS:
            if name not in resolved:
                resolved.append(name)
        else:
            unknown.append(raw.strip())
    if unknown:
        raise ValueError(f"unknown field(s): {', '.join(unknown)}. Valid: {', '.join(FIELDS)}")
    return resolved or None


def select_fields(data: dict, fields: list[str] | None) -> dict:
    if not fields:
        return data
    return {k: v for k, v in data.items() if k in fields or k in ALWAYS_KEPT}


# =========================================================================== JSON

def to_json(data: dict | list[dict]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


# =========================================================================== CSV (one row per CV)

def _period(entry: dict) -> str:
    start, end = entry.get("start"), entry.get("end")
    return f"{start or '?'} – {end or '?'}" if (start or end) else ""


def _job(e: dict) -> str:
    who = " @ ".join(x for x in (e.get("title"), e.get("company")) if x) or "?"
    if e.get("kind") == "volunteering":
        who += " [volunteering]"
    return f"{who} ({_period(e)})" if _period(e) else who


def _school(e: dict) -> str:
    parts = [e.get("degree"), e.get("field_of_study"), e.get("institution")]
    text = ", ".join(p for p in parts if p) or "?"
    return f"{text} ({_period(e)})" if _period(e) else text


def flatten(data: dict) -> dict[str, str]:
    """Turn one CV dict into flat CSV columns (lists joined with '; ')."""
    def join(items: Iterable) -> str:
        return "; ".join(str(i) for i in items if i)

    def num(value) -> str:
        return "" if value is None else str(value)

    row = {"source": data.get("source", "")}
    for key in data:
        if key in ("source", "format", "sections"):
            continue
        value = data[key]
        if key == "links":
            row.update({"linkedin": value.get("linkedin") or "", "github": value.get("github") or "",
                        "website": value.get("website") or "", "other_links": join(value.get("other", []))})
        elif key == "experience":
            row["experience"] = join(_job(e) for e in value)
        elif key == "education":
            row["education"] = join(_school(e) for e in value)
        elif key == "languages":
            row["languages"] = join(f"{lang['language']} ({lang['level']})" for lang in value)
        elif key == "job_match":
            row.update({"match_score": num(value.get("score")), "match_has": join(value.get("matched_skills", [])),
                        "match_missing": join(value.get("missing_skills", [])),
                        "match_language_gaps": join(value.get("language_gaps", []))})
        elif isinstance(value, list):
            row[key] = join(value)
        else:
            row[key] = num(value)
    return row


def to_csv(rows: list[dict]) -> str:
    flat = [flatten(r) for r in rows]
    columns: list[str] = []
    for row in flat:
        columns.extend(c for c in row if c not in columns)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(flat)
    return buf.getvalue()


# =========================================================================== console table

def print_table(data: dict, console=None) -> None:
    """Pretty-print one CV with rich (coloured tables); plain text if rich is missing."""
    try:
        from rich.console import Console
    except ImportError:  # pragma: no cover - rich is a dependency, this is a safety net
        print(to_text(data))
        return
    console = console or Console()
    for renderable in _rich_renderables(data):
        console.print(renderable)


def _rich_renderables(data: dict):
    from rich import box
    from rich.panel import Panel
    from rich.table import Table

    title = data.get("name") or "(name not found)"
    yield Panel.fit(f"[bold]{title}[/bold]\n[dim]{data.get('source', '')} · {str(data.get('format', '')).upper()}[/dim]",
                    border_style="cyan")

    contact = Table(box=box.SIMPLE, show_header=False, pad_edge=False)
    contact.add_column(style="bold cyan", no_wrap=True)
    contact.add_column()
    links = data.get("links") or {}
    rows = [
        ("Email", ", ".join(data.get("emails") or [])),
        ("Phone", ", ".join(data.get("phones") or [])),
        ("LinkedIn", links.get("linkedin")), ("GitHub", links.get("github")),
        ("Website", links.get("website")), ("Other links", ", ".join(links.get("other") or [])),
        ("Date of birth", data.get("date_of_birth")), ("Address", data.get("address")),
        ("Postal code", data.get("postal_code")), ("City", data.get("city")),
        ("Driving licence", ", ".join(data.get("driving_license") or [])),
        ("Experience", _years(data.get("total_experience_years"), data.get("stated_experience_years"))),
        ("Completeness", _completeness(data)),
    ]
    for label, value in rows:
        if value:
            contact.add_row(label, str(value))
    if contact.row_count:
        yield contact

    if data.get("summary"):
        yield Panel(data["summary"], title="Summary", title_align="left", border_style="dim")

    if data.get("experience"):
        t = Table(title="Experience", title_justify="left", box=box.ROUNDED, header_style="bold")
        for col in ("Title", "Company", "Period", "Months"):
            t.add_column(col, justify="right" if col == "Months" else "left")
        for e in data["experience"]:
            title = (e.get("title") or "") + (" [dim](volunteering)[/dim]" if e.get("kind") == "volunteering" else "")
            t.add_row(title, e.get("company") or "", _period(e), _str(e.get("months")))
        yield t

    if data.get("education"):
        t = Table(title="Education", title_justify="left", box=box.ROUNDED, header_style="bold")
        for col in ("Degree", "Field", "Institution", "Period", "GPA"):
            t.add_column(col)
        for e in data["education"]:
            degree = e.get("degree") or ""
            if e.get("degree_level"):
                degree = f"{degree} [dim]({e['degree_level']})[/dim]".strip()
            gpa = e.get("gpa") or ""
            if gpa and e.get("gpa_scale"):
                gpa = f"{gpa}/{e['gpa_scale']}"
            t.add_row(degree, e.get("field_of_study") or "", e.get("institution") or "", _period(e), gpa)
        yield t

    if data.get("skills"):
        yield Panel(", ".join(data["skills"]), title=f"Skills ({len(data['skills'])})", title_align="left",
                    border_style="green")
    if data.get("languages"):
        yield Panel(" · ".join(f"{lang['language']} [bold]{lang['level']}[/bold]" for lang in data["languages"]),
                    title="Languages", title_align="left", border_style="blue")
    if data.get("certifications"):
        yield Panel("\n".join(f"• {c}" for c in data["certifications"]), title="Certifications",
                    title_align="left", border_style="magenta")
    if data.get("job_match"):
        yield _job_match_panel(data["job_match"])
    for issue in data.get("issues") or []:
        yield f"[magenta]? {issue}[/magenta]"
    for warning in data.get("warnings") or []:
        yield f"[yellow]⚠ {warning}[/yellow]"


def _completeness(data: dict) -> str:
    if data.get("completeness") is None:
        return ""
    missing = data.get("missing") or []
    return f"{data['completeness']}%" + (f" (missing: {', '.join(missing)})" if missing else "")


def _job_match_panel(m: dict):
    from rich.panel import Panel

    colour = "green" if m["score"] >= 75 else "yellow" if m["score"] >= 50 else "red"
    lines = [f"[bold {colour}]{m['score']}% match[/bold {colour}]   "
             + "  ".join(f"{k}: {v}%" for k, v in m["criteria"].items())]
    if m["matched_skills"]:
        lines.append(f"[green]✓ Has:[/green] {', '.join(m['matched_skills'])}")
    if m["missing_skills"]:
        lines.append(f"[red]✗ Missing:[/red] {', '.join(m['missing_skills'])}")
    if m["optional_skills"]:
        lines.append(f"[dim]Nice to have:[/dim] {', '.join(m['optional_skills'])}"
                     + (f"  (has {', '.join(m['matched_optional'])})" if m["matched_optional"] else ""))
    if m["required_years"] is not None:
        lines.append(f"Experience: needs {m['required_years']:g} years, has {m['candidate_years'] or 0:g}")
    if m["required_degree"]:
        lines.append(f"Degree: needs {m['required_degree']}, has {m['candidate_degree'] or 'none found'}")
    for gap in m["language_gaps"]:
        lines.append(f"[red]✗ Language:[/red] {gap}")
    return Panel("\n".join(lines), title="Job match", title_align="left", border_style=colour)


def to_text(data: dict) -> str:
    """Plain-text rendering, used when rich is not available."""
    lines = [f"== {data.get('name') or '(name not found)'} ==  [{data.get('source', '')}]"]
    for key, value in data.items():
        if key in ("name", "source", "format", "sections") or value in (None, [], {}, ""):
            continue
        if key == "experience":
            value = "; ".join(_job(e) for e in value)
        elif key == "education":
            value = "; ".join(_school(e) for e in value)
        elif key == "languages":
            value = ", ".join(f"{lang['language']} ({lang['level']})" for lang in value)
        elif key == "links":
            value = ", ".join(f"{k}: {v}" for k, v in value.items() if v)
        elif isinstance(value, list):
            value = ", ".join(map(str, value))
        if value:
            lines.append(f"{key.replace('_', ' ').capitalize():<24} {value}")
    return "\n".join(lines)


def print_batch_table(rows: list[dict], console=None) -> None:
    """One line per CV: a summary of a folder."""
    from rich import box
    from rich.console import Console
    from rich.table import Table

    console = console or Console()
    with_match = any(r.get("job_match") for r in rows)
    if with_match:   # rank the candidates
        rows = sorted(rows, key=lambda r: -(r.get("job_match") or {}).get("score", -1))
    t = Table(title=f"{len(rows)} CV(s)" + (", best match first" if with_match else ""),
              box=box.ROUNDED, header_style="bold")
    columns = ["File", "Name", "Email", "Phone", "Years", "Skills", "Complete"] + (["Match"] if with_match else []) + ["Notes"]
    for col in columns:
        t.add_column(col, justify="right" if col in ("Years", "Skills", "Complete", "Match") else "left",
                     overflow="fold")
    for r in rows:
        warnings = r.get("warnings") or []
        # Only the first clause of the first warning: the table is a summary.
        notes = warnings[0].split(";")[0].rstrip(".") + (" (+more)" if len(warnings) > 1 else "") if warnings else ""
        cells = [_basename(r.get("source", "")), r.get("name") or "", (r.get("emails") or [""])[0],
                 (r.get("phones") or [""])[0], _str(r.get("total_experience_years")),
                 str(len(r.get("skills") or [])),
                 f"{r['completeness']}%" if r.get("completeness") is not None else ""]
        if with_match:
            cells.append(f"[bold]{r['job_match']['score']}%[/bold]" if r.get("job_match") else "")
        cells.append(f"[yellow]{notes}[/yellow]" if notes else "")
        t.add_row(*cells)
    console.print(t)


def _years(total, stated) -> str:
    parts = []
    if total is not None:
        parts.append(f"{total} years (from dates)")
    if stated is not None:
        parts.append(f"{stated:g} years (stated)")
    return ", ".join(parts)


def _str(value) -> str:
    return "" if value is None else str(value)


def _basename(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]


# =========================================================================== highlighting

# One colour per highlighted regex (background colour, readable with dark text).
HIGHLIGHT_COLOURS = {
    "SECTION_HEADER": "#c7d2fe", "EMAIL": "#bbf7d0", "EMAIL_OBFUSCATED": "#86efac", "URL": "#a5f3fc",
    "PHONE": "#fde68a", "DOB": "#fbcfe8", "DATE_RANGE": "#fed7aa", "DATE": "#ffedd5", "DEGREE": "#ddd6fe",
    "GPA": "#e9d5ff", "LANGUAGE_LEVEL": "#bae6fd", "MOTHER_TONGUE": "#7dd3fc", "ADDRESS": "#d9f99d",
    "POSTAL_CODE": "#bef264", "DRIVING_LICENSE": "#fecaca", "YEARS_EXPERIENCE": "#fef08a", "NAME": "#f5d0fe",
}

# Which regexes to highlight, in priority order: when two matches overlap, the first wins.
HIGHLIGHT_PATTERNS = (
    "SECTION_HEADER", "EMAIL", "EMAIL_OBFUSCATED", "URL", "PHONE", "DOB", "DATE_RANGE", "DATE",
    "DEGREE", "GPA", "LANGUAGE_LEVEL", "MOTHER_TONGUE", "ADDRESS", "POSTAL_CODE", "DRIVING_LICENSE",
    "YEARS_EXPERIENCE", "NAME",
)


def find_highlights(text: str, names: Iterable[str] = HIGHLIGHT_PATTERNS) -> list[tuple[int, int, str]]:
    """Non-overlapping (start, end, pattern_name) spans of regex matches in `text`, sorted by position."""
    taken: list[tuple[int, int, str]] = []
    for name in names:
        regex = P.PATTERNS[name].regex
        for m in regex.finditer(text):
            start, end = m.span("name") if name == "NAME" else m.span()
            # Trim surrounding whitespace (some patterns allow leading spaces).
            while start < end and text[start].isspace():
                start += 1
            while end > start and text[end - 1].isspace():
                end -= 1
            if start < end and all(end <= a or start >= b for a, b, _ in taken):
                taken.append((start, end, name))
    return sorted(taken)


def segments(text: str, spans: list[tuple[int, int, str]]) -> list[tuple[str, str | None]]:
    """Split `text` into (piece, pattern_name_or_None) for rendering highlights."""
    out, pos = [], 0
    for start, end, name in spans:
        if start > pos:
            out.append((text[pos:start], None))
        out.append((text[start:end], name))
        pos = end
    if pos < len(text):
        out.append((text[pos:], None))
    return out


def print_highlighted(text: str, console=None) -> None:
    """Print the CV text with every regex match coloured by pattern, plus a legend."""
    from rich.console import Console
    from rich.text import Text

    console = console or Console()
    spans = find_highlights(text)
    body = Text(text)
    for start, end, name in spans:
        body.stylize(f"black on {HIGHLIGHT_COLOURS[name]}", start, end)
    used = [n for n in HIGHLIGHT_PATTERNS if any(name == n for _, _, name in spans)]
    legend = Text(f"{len(spans)} regex matches: ")
    for name in used:
        legend.append(f" {name} ", style=f"black on {HIGHLIGHT_COLOURS[name]}")
        legend.append(" ")
    console.print(legend)
    console.print(body)
