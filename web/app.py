"""Flask web interface: upload a CV, see the extracted information and the regex matches.

Run with:  python -m cv_parser web      (or: python web/app.py)
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from flask import Flask, render_template, request
from werkzeug.utils import secure_filename

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # allow `python web/app.py`
    sys.path.insert(0, str(ROOT))

from cv_parser import formatters as fmt  # noqa: E402
from cv_parser.extractors import EXTENSION_FORMATS, ExtractionError, extract  # noqa: E402
from cv_parser.normalizer import normalize  # noqa: E402
from cv_parser.parser import parse_document  # noqa: E402
from cv_parser.patterns import PATTERNS  # noqa: E402

MAX_UPLOAD_MB = 10
ACCEPT = ",".join(sorted(EXTENSION_FORMATS))

# One colour per highlighted regex (background, readable with dark text).
HIGHLIGHT_COLOURS = {
    "SECTION_HEADER": "#c7d2fe", "EMAIL": "#bbf7d0", "EMAIL_OBFUSCATED": "#86efac", "URL": "#a5f3fc",
    "PHONE": "#fde68a", "DOB": "#fbcfe8", "DATE_RANGE": "#fed7aa", "DATE": "#ffedd5", "DEGREE": "#ddd6fe",
    "GPA": "#e9d5ff", "LANGUAGE_LEVEL": "#bae6fd", "MOTHER_TONGUE": "#7dd3fc", "ADDRESS": "#d9f99d",
    "POSTAL_CODE": "#bef264", "DRIVING_LICENSE": "#fecaca", "YEARS_EXPERIENCE": "#fef08a", "NAME": "#f5d0fe",
}


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

    def page(**context):
        return render_template("index.html", accept=ACCEPT, max_mb=MAX_UPLOAD_MB,
                               colours=HIGHLIGHT_COLOURS, descriptions={k: PATTERNS[k].description
                                                                        for k in HIGHLIGHT_COLOURS}, **context)

    @app.get("/")
    def index():
        return page()

    @app.post("/")
    def upload():
        file = request.files.get("cv")
        if file is None or not file.filename:
            return page(error="Choose a CV file first."), 400

        original = file.filename
        suffix = Path(original).suffix.lower()
        safe = secure_filename(original) or f"cv{suffix}"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / safe
            file.save(path)
            try:
                doc = extract(path)
            except ExtractionError as exc:
                return page(error=str(exc).replace(str(path), original).replace(safe, original)), 400

        result = parse_document(doc, source=original)
        data = result.to_dict()
        text = normalize(doc.text)
        spans = fmt.find_highlights(text)
        used = sorted({name for _, _, name in spans}, key=list(HIGHLIGHT_COLOURS).index)
        return page(result=data, filename=original, json_text=fmt.to_json(data),
                    segments=fmt.segments(text, spans), used_patterns=used,
                    match_count=len(spans))

    @app.errorhandler(413)
    def too_large(_):
        return page(error=f"The file is larger than {MAX_UPLOAD_MB} MB."), 413

    return app


if __name__ == "__main__":
    create_app().run(debug=False)
