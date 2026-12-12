"""Split CV text into named sections using the SECTION_HEADER regex."""

from __future__ import annotations

from dataclasses import dataclass, field

from cv_parser.patterns import SECTION_HEADER, SECTION_KEYWORDS

HEADER_KEY = "header"  # text before the first heading: usually name and contact details


@dataclass
class Section:
    key: str
    titles: list[str] = field(default_factory=list)   # heading lines as written
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.lines).strip()

    @property
    def non_empty_lines(self) -> list[str]:
        return [line for line in self.lines if line.strip()]


def split_sections(text: str) -> dict[str, Section]:
    """Return sections keyed by canonical name, in order of first appearance.

    Text before the first heading goes to the "header" section. Two headings with
    the same meaning ("Skills" and "Competențe digitale") are merged. Inline content
    after a colon ("Skills: Python, Go") becomes the first line of the section.
    """
    sections: dict[str, Section] = {HEADER_KEY: Section(HEADER_KEY)}
    current = sections[HEADER_KEY]

    for line in text.split("\n"):
        match = SECTION_HEADER.match(line)
        if match:
            key = _section_key(match)
            current = sections.setdefault(key, Section(key))
            current.titles.append(line.strip())
            inline = (match.group("inline") or "").strip()
            if inline:
                current.lines.append(inline)
        else:
            current.lines.append(line)

    if not sections[HEADER_KEY].text:
        del sections[HEADER_KEY]
    return sections


def _section_key(match) -> str:
    for key in SECTION_KEYWORDS:
        if match.group(key) is not None:
            return key
    raise AssertionError("SECTION_HEADER matched without a section group")  # pragma: no cover
