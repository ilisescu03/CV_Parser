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
from cv_parser.anonymizer import anonymize_result, anonymize_text, link_values  # noqa: E402
from cv_parser.matcher import match_job  # noqa: E402
from cv_parser.extractors import EXTENSION_FORMATS, ExtractionError, extract  # noqa: E402
from cv_parser.normalizer import normalize  # noqa: E402
from cv_parser.parser import parse_document  # noqa: E402
from cv_parser.patterns import PATTERNS  # noqa: E402

MAX_UPLOAD_MB = 10
ACCEPT = ",".join(sorted(EXTENSION_FORMATS))

HIGHLIGHT_COLOURS = fmt.HIGHLIGHT_COLOURS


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

        job_text = (request.form.get("job") or "").strip()
        anonymize = request.form.get("anonymize") == "on"

        result = parse_document(doc, source=original)
        if job_text:
            result.job_match = match_job(result, job_text).to_dict()
        data = result.to_dict()
        text = normalize(doc.text)
        if anonymize:
            data = anonymize_result(data)
            text = anonymize_text(text, result.name, link_values(result.links))
            original = data["source"]
        spans = fmt.find_highlights(text)
        used = sorted({name for _, _, name in spans}, key=list(HIGHLIGHT_COLOURS).index)
        return page(result=data, filename=original, json_text=fmt.to_json(data),
                    segments=fmt.segments(text, spans), used_patterns=used,
                    match_count=len(spans), job_text=job_text, anonymize=anonymize)

    @app.errorhandler(413)
    def too_large(_):
        return page(error=f"The file is larger than {MAX_UPLOAD_MB} MB."), 413

    return app


if __name__ == "__main__":
    create_app().run(debug=False)
