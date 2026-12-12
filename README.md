# CV_Parser

Regex-driven extraction of author information from CVs (PDF, DOCX, HTML, TXT).
Course project for *Programarea translatoarelor*.

> Work in progress: full usage documentation arrives in Phase 7.

## Setup (Windows)

```powershell
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt     # or requirements.txt for runtime only
```

On Linux/macOS use `python3 -m venv .venv` and `source .venv/bin/activate`.

## Development

```powershell
python samples/generate_samples.py      # (re)build the sample CVs in samples/
python -m pytest                        # run the tests
python -m cv_parser --version           # run the CLI
python -m cv_parser extract samples\cv_ro.pdf         # show the cleaned text of a CV
python -m cv_parser extract samples\cv_ro.pdf --raw   # text before clean-up
```
