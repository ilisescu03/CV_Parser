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

SAMPLES_DIR = ROOT / "samples"
# Sample CVs the upload page offers as one-click demos: file name -> button label.
# Only these names can be requested, so a form value can never point outside samples/.
SAMPLES = {
    "cv_en.pdf": "English PDF",
    "cv_ro.pdf": "Romanian PDF",
    "cv_tables.docx": "Word tables",
    "cv_europass.html": "Europass HTML",
    "cv_messy.txt": "Messy TXT",
}
SAMPLE_JOB = SAMPLES_DIR / "jobs" / "job_backend.txt"

# CEFR level -> width of the language bar (native = full).
LEVEL_PERCENT = {"A1": 17, "A2": 33, "B1": 50, "B2": 67, "C1": 83, "C2": 100, "native": 100}

HIGHLIGHT_COLOURS = fmt.HIGHLIGHT_COLOURS


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

    sample_job = SAMPLE_JOB.read_text(encoding="utf-8") if SAMPLE_JOB.exists() else ""

    def page(**context):
        context.setdefault("anonymize", False)
        context.setdefault("job_text", "")
        return render_template("index.html", accept=ACCEPT, max_mb=MAX_UPLOAD_MB,
                               samples=SAMPLES, sample_job=sample_job, level_percent=LEVEL_PERCENT,
                               colours=HIGHLIGHT_COLOURS, descriptions={k: PATTERNS[k].description
                                                                        for k in HIGHLIGHT_COLOURS}, **context)

    @app.get("/")
    def index():
        return page()

    @app.post("/")
    def upload():
        job_text = (request.form.get("job") or "").strip()
        anonymize = request.form.get("anonymize") == "on"
        options = {"job_text": job_text, "anonymize": anonymize}

        sample = request.form.get("sample")
        file = request.files.get("cv")
        if sample:
            if sample not in SAMPLES:
                return page(error="Unknown sample file.", **options), 400
            original = sample
            try:
                doc = extract(SAMPLES_DIR / sample)
            except ExtractionError as exc:
                return page(error=str(exc), **options), 400
        elif file is None or not file.filename:
            return page(error="Choose a CV file first, or try one of the samples.", **options), 400
        else:
            original = file.filename
            suffix = Path(original).suffix.lower()
            safe = secure_filename(original) or f"cv{suffix}"
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / safe
                file.save(path)
                try:
                    doc = extract(path)
                except ExtractionError as exc:
                    message = str(exc).replace(str(path), original).replace(safe, original)
                    return page(error=message, **options), 400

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
                    csv_text=fmt.to_csv([data]), initials=initials(data.get("name")),
                    headline=headline(data), segments=fmt.segments(text, spans), used_patterns=used,
                    match_count=len(spans), **options)

    @app.errorhandler(413)
    def too_large(_):
        return page(error=f"The file is larger than {MAX_UPLOAD_MB} MB."), 413

    return app


def initials(name: str | None) -> str:
    """'Ana-Maria Popescu' -> 'AP'; a hidden or missing name gives '?'."""
    if not name or name.startswith("["):
        return "?"
    parts = name.split()
    letters = parts[0][:1] + (parts[-1][:1] if len(parts) > 1 else "")
    return letters.upper()


def headline(data: dict) -> str:
    """Short line under the name: latest job title, years of experience, city."""
    pieces = []
    work = [e for e in data.get("experience") or [] if e.get("kind") != "volunteering" and e.get("title")]
    if work:
        pieces.append(work[0]["title"])
    years = data.get("total_experience_years")
    if years:
        pieces.append(f"{years:g} years of experience")
    if data.get("city"):
        pieces.append(data["city"])
    return " · ".join(pieces)


if __name__ == "__main__":
    create_app().run(debug=False)
