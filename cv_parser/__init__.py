"""CV_Parser: regex-driven extraction of author information from CVs (PDF, DOCX, HTML, TXT)."""

import sys

# The regexes use possessive quantifiers (e.g. \d{1,5}+), which Python's `re` supports from 3.11.
if sys.version_info < (3, 11):
    raise SystemExit("CV_Parser needs Python 3.11 or newer "
                     f"(this is Python {sys.version_info.major}.{sys.version_info.minor}).")

__version__ = "1.0.0"
