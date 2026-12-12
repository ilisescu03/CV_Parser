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

## Parse a CV

```powershell
python -m cv_parser parse samples\cv_en.pdf                  # print the result as JSON
python -m cv_parser parse samples\cv_ro.pdf -o result.json   # save it to a file
python -m cv_parser parse samples\cv_ro.pdf --sections       # also include each section's text
```

Extracted fields: name, emails (also obfuscated ones), phones (normalised to `+40...`), LinkedIn / GitHub /
website links, date of birth, address, postal code and city, driving licence, summary, experience
(title, company, period, months, description), education (institution, degree and level, field of study,
period, GPA), skills, languages with levels, certifications, total years of experience (overlapping jobs
counted once) and the years stated in the text.

## Try the regular expressions

```powershell
python -m cv_parser regex                                        # list all regexes with examples
python -m cv_parser regex PHONE "Tel: 0745.123.456, years 2019 2020 2021"
python -m cv_parser regex DATE_RANGE --file samples\cv_en.pdf    # run one regex on a CV
python -m cv_parser regex EMAIL "a@example.com" --pattern        # also print the regex itself
```

## Regular expressions

All patterns live in [`cv_parser/patterns.py`](cv_parser/patterns.py), each commented part by part.

| Name | Extracts | Edge cases handled |
|------|----------|--------------------|
| `EMAIL` | Email addresses | `+tags`, sub-domains, `.co.uk`, upper case, trailing punctuation, no leading/trailing dot |
| `EMAIL_OBFUSCATED` | `name [at] domain [dot] com` | `[] () {} <>` brackets, `arond`/`punct` (RO); plain `" at "` only counts with an obfuscated dot, so "Engineer at Acme.io" is not an email |
| `PHONE` | Phone numbers | `+40`, `0040`, `(0230)`, separators `space . -`, extensions; rejects lists of years, dates, postal codes, IP addresses, numbers glued to words |
| `URL` | Web links | With or without `https://`/`www.`; bare domains only with a path, so `Node.js` and `ASP.NET` are not links; no trailing punctuation |
| `LINKEDIN` / `GITHUB` | Profile handle | Country sub-domains, `%`-encoded slugs; GitHub username rules, skips `/orgs`, `/topics`... |
| `DATE` | One date | `03/2020`, `01.2020`, `2021-03`, `Mar 2020`, `martie 2020`, `14 March 1998`, `05.07.2001`; invalid days/months rejected |
| `DATE_RANGE` | Start and end of a period | `-`, `–`, `—`, `to`, `până în`; open end `Present`, `Current`, `now`, `Prezent`, `în prezent`; `2021-03` read as March 2021, not a range |
| `SECTION_HEADER` | Section headings (EN + RO) | Numbering (`1.`, `II)`), decorations, missing diacritics, inline content (`Skills: Python, Go`), 13 section types |
| `NAME` | The person's name line | Diacritics, `Ana-Maria`, `POPESCU`, `O'Brien`, `McDonald`, initials, `van`/`de`; labels (`Name:`, `Nume și prenume:`); skips headings, job titles, companies, "Curriculum Vitae" |
| `DEGREE` | Bachelor / master / doctorate / high school | `B.Sc.`, `BSc`, `Licență`, `Inginer`, `M.Sc.`, `Masterat`, `MBA`, `Ph.D.`, `Doctorat`, `Bacalaureat` |
| `GPA` | Grade and scale | `GPA: 3.8/4.0`, `Media: 9,45` (decimal comma), bare `9.45/10` only with a grade scale |
| `LANGUAGE_LEVEL` / `MOTHER_TONGUE` | Language and level | CEFR `A1`–`C2`, `C1/C2`, `B2-C1`, `native`, `fluent`, `mediu`; EN and RO language names; `Limba maternă: română` |
| `DOB` | Date of birth | EN and RO labels (`Data nașterii`, `Născută la`), all date formats above |
| `POSTAL_CODE` / `ADDRESS` | Address parts | RO 6-digit codes with a label or before a city; `Str.`, `Bd.`, `Calea`, `Șos.`; `221 Baker Street` |
| `DRIVING_LICENSE` | Licence categories | `B, BE`, `B1/BE`, `A, B și C`; case-sensitive categories so the Romanian word "a" is not category A |
| `SKILLS_SPLIT` | Splits a skills list | `, ; • · \|`, `" / "`, `" - "`, `and`/`și`; keeps `C++`, `C#`, `.NET`, `Node.js`, `CI/CD` intact |
| `YEARS_EXPERIENCE` | Stated experience | `5+ years of experience`, `2.5 years`, `3 ani de experiență` |
| `JOB_TITLE_HINT` / `COMPANY_HINT` / `INSTITUTION` | Which part is the title, the company or the school | Lets `Acme Systems \| Backend Developer` be read correctly even when the company comes first |

### Known limitations

- Six digits followed by a capitalised word (`ID 123456 Python`) can look like a postal code.
- `2010-11` is read as November 2010 (ISO year-month), not as the range 2010–2011.
- A year-only period counts from January of the first year to December of the last (`2019 - 2021` = 36 months).
- A capitalised two-word line that is not in the stop-word list (`Spring Boot`) can look like a name; the parser therefore looks for the name only near the top of the CV.
