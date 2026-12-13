"""Text clean-up applied before the regexes run.

Extraction from PDF, DOCX and HTML leaves artefacts that would make the regexes
fail or miss matches: ligature characters, non-breaking and zero-width spaces,
two different encodings of Romanian ș/ț, words hyphenated across lines, and
inconsistent whitespace. `normalize()` removes those while **keeping the line
structure**, because section detection works line by line.
"""

from __future__ import annotations

import re
import unicodedata

# Typographic ligatures that PDF text extraction emits as single characters.
LIGATURES = {
    "ﬀ": "ff",
    "ﬁ": "fi",
    "ﬂ": "fl",
    "ﬃ": "ffi",
    "ﬄ": "ffl",
    "ﬅ": "st",
    "ﬆ": "st",
}

# Romanian: s/t with cedilla (legacy, wrong) -> with comma below (correct).
CEDILLA_TO_COMMA = {"ş": "ș", "Ş": "Ș", "ţ": "ț", "Ţ": "Ț"}

# Unusual dash characters -> plain hyphen. En dash (–) and em dash (—) are kept:
# they carry meaning in date ranges and the regexes accept them explicitly.
DASHES = {
    "‐": "-",  # hyphen
    "‑": "-",  # non-breaking hyphen
    "‒": "-",  # figure dash
    "―": "—",  # horizontal bar
    "−": "-",  # minus sign
    "﹣": "-",  # small hyphen-minus
    "－": "-",  # full-width hyphen-minus
}

QUOTES = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"', "«": '"', "»": '"',
}

# Space-like characters -> normal space.
SPACES = {ch: " " for ch in "         "
                            "      　\t\v"}

# Invisible characters -> removed.
INVISIBLE = {ch: "" for ch in "​‌‍⁠﻿"}

_TRANSLATION = str.maketrans({**LIGATURES, **CEDILLA_TO_COMMA, **DASHES, **QUOTES, **SPACES, **INVISIBLE})

# Romanian + basic Latin lower-case letters, for hyphenation decisions.
_LOWER = r"a-zăâîșțéèëöüäç"

# "devel-\n  oper" -> "developer": a line ending in letter + hyphen followed by a line
# starting with a lower-case letter is a word split by the PDF line break.
_HYPHENATED_WORD = re.compile(rf"([{_LOWER}])-\n[ ]*([{_LOWER}])")
# "2019-\n2021" -> "2019-2021": a number range split across lines keeps its hyphen.
_HYPHENATED_NUMBER = re.compile(r"(\d)-\n[ ]*(\d)")
# Soft hyphen (U+00AD) marks an optional break: remove it, and join the line if it ends one.
_SOFT_HYPHEN_BREAK = re.compile("­\n[ ]*")
# Icon-font glyphs (U+E000–U+F8FF: the phone / envelope / pin icons of CV templates)
# and trademark signs ("Microsoft Office™") carry no text.
_ICONS_AND_MARKS = re.compile("[\ue000-\uf8ff™®]")
_MULTI_SPACE = re.compile(r" {2,}")
_MANY_BLANK_LINES = re.compile(r"\n{3,}")


def normalize(text: str) -> str:
    """Return `text` cleaned for regex matching, one CV line per output line."""
    if not text:
        return ""

    # Compose letters + combining marks (e.g. "s" + U+0326) into single characters.
    text = unicodedata.normalize("NFC", text)

    # Unify line endings; form feeds separate PDF pages.
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n\n")
    text = text.replace(" ", "\n").replace(" ", "\n\n")

    text = _SOFT_HYPHEN_BREAK.sub("", text).replace("­", "")
    text = text.translate(_TRANSLATION)
    text = _ICONS_AND_MARKS.sub(" ", text)

    # Per-line whitespace clean-up before joining hyphenated words.
    lines = [_MULTI_SPACE.sub(" ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)

    text = _HYPHENATED_WORD.sub(r"\1\2", text)
    text = _HYPHENATED_NUMBER.sub(r"\1-\2", text)

    text = _MANY_BLANK_LINES.sub("\n\n", text)
    return text.strip()
