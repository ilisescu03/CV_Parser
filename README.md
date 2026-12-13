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

## Three ways to use it

### 1. Command line

```powershell
python -m cv_parser parse samples\cv_en.pdf                          # coloured tables (default)
python -m cv_parser parse samples\cv_en.pdf -f json                  # JSON on the screen
python -m cv_parser parse samples\cv_en.pdf --fields name,email,phone,skills
python -m cv_parser parse samples\cv_ro.pdf -o result.json           # format taken from the extension
python -m cv_parser parse samples\cv_ro.pdf -o result.csv            # CSV that opens correctly in Excel
python -m cv_parser parse samples\cv_ro.pdf -f json --sections       # also each section's raw text

python -m cv_parser batch samples                                    # summary table of a whole folder
python -m cv_parser batch samples -o results.csv                     # one CSV row per CV
python -m cv_parser batch D:\CVs --recursive -f json -o all.json     # include sub-folders
```

`--fields` accepts any of: `name, emails, phones, links, date_of_birth, address, postal_code, city,
driving_license, summary, experience, education, skills, languages, certifications,
total_experience_years, stated_experience_years`, plus short aliases such as `email`, `phone`, `dob`,
`jobs`, `school`, `skill`, `lang`.

A file that can't be read (corrupt, unsupported, scanned) gives a clear error and exit code 1 for
`parse`; in `batch` it becomes a row with the error in the notes, and the other files are still parsed.

### 2. Interactive menu

```powershell
python -m cv_parser
```

```
===== CV Parser =====
1. Parse a CV file
2. Parse all CVs in a folder
3. Show one field of the last result
4. Export the last result (JSON / CSV)
5. Show the regex list / try a regex
0. Exit
```

Paths can be pasted with or without quotes (Windows "Copy as path" adds them).

### 3. Web interface

```powershell
python -m cv_parser web            # then open http://127.0.0.1:5000
python -m cv_parser web --port 8080
```

- **Upload page:** drag a CV onto the drop zone (or browse), or click one of the sample buttons to try
  the app without a file of your own. Switches turn on "Hide personal data" and "Compare with a job"
  (with a "Use a sample job ad" link).
- **Results page:** a summary with the name, latest job, years of experience and two dials (completeness
  and job match), a "things to check" box, and three tabs:
  - **Overview:** experience timeline, education, skills, languages (CEFR bars), contact details with
    copy buttons, and the job match.
  - **Highlighted text:** the CV text with every regex match in its own colour; click a regex name to
    show only its matches.
  - **JSON & export:** download or copy the JSON, or download a CSV row (opens correctly in Excel).

Uploaded files are deleted right after parsing; the limit is 10 MB. The page works on phones too.

## Extras

### Completeness score and checks

Every result has a `completeness` score (0–100%, weighted: name, email, experience, education and skills
15 each; phone 10; languages, links and address 5 each), the list of `missing` fields, and `issues`:
values that were found but look wrong and should be checked by a person:

- the name had to be guessed from the email address;
- a phone number in an unknown format;
- a date of birth that gives an unlikely age;
- a job that ends before it starts, or starts in the future;
- a grade higher than its scale (`GPA 4.5/4.0`);
- the CV claims more years of experience than its job dates add up to ("5+ years" is read as a minimum).

### Compare with a job description

```powershell
python -m cv_parser parse samples\cv_en.pdf --match samples\jobs\job_backend.txt
python -m cv_parser parse samples\cv_ro.pdf --match "Python, Docker, 3 years of experience, English B2"
python -m cv_parser batch samples --match samples\jobs\job_backend.txt          # ranks the candidates
```

The same regexes read the job description: skills from the skill list, `YEARS_EXPERIENCE`, `DEGREE`
and `LANGUAGE_LEVEL`. Skills written as alternatives ("FastAPI or Django", "AWS/Azure", "Java sau
Kotlin") count as one requirement met by either; skills after "Nice to have" / "Constituie un avantaj"
(`NICE_TO_HAVE`) are a bonus, not a requirement. The score weighs skills 60%, experience 15%,
languages 15% and degree 10% (re-weighted when the job doesn't mention one of them).

### Hide personal data

```powershell
python -m cv_parser extract samples\cv_ro.pdf --anonymize > cv_anonim.txt   # CV text to share
python -m cv_parser parse samples\cv_ro.pdf --anonymize -f json             # result without personal data
python -m cv_parser batch samples --match samples\jobs\job_backend.txt --anonymize -o ranking.csv
```

Name, emails (also obfuscated), phones, links, date of birth, street address, postal code and the file
name become `[NAME]`, `[EMAIL]`, `[PHONE]`, `[LINK]`... Skills, experience, education and the city stay.
The name is only replaced where two or more of its parts appear together, so a candidate called Mihai
does not turn "Liceul Mihai Eminescu" into "Liceul [NAME] Eminescu".

### Highlighted regex matches in the terminal

```powershell
python -m cv_parser parse samples\cv_messy.txt --highlight
```

Prints the CV text with every regex match coloured by pattern (the same view as on the web page).

The menu has these as options 6 (compare with a job) and 7 (highlighted text), and the web page has
switches for both.

### Extracted fields

Extracted fields: name, emails (also obfuscated ones), phones (normalised to `+40...`), LinkedIn / GitHub /
website links, date of birth, address, postal code and city, driving licence, summary, experience
(title, company, period, months, description), education (institution, degree and level, field of study,
period, GPA), skills, languages with levels, certifications, total years of experience (overlapping jobs
counted once), the years stated in the text, and the completeness score with missing fields and issues.
Volunteering is listed with the experience (marked as volunteering) but not counted in the years of work.

### Layouts tested on real CVs

Besides the generated samples, the parser was checked on real CVs (kept out of the repository):

- **Two-column templates with a sidebar** (contact details on the left, content on the right): the PDF
  reader finds the empty strip between the columns and reads the sidebar first, then the main column,
  instead of mixing both on each line. Lines that run across the page stay whole.
- **Europass CVs**: the repeated page footer (`© European Union ... Page 2 / 3`) is removed; labels such
  as `PERSONAL SKILLS`, `Mother tongue(s) Greek, English`, `Driving licence ▪ B` and the language
  self-assessment grid (`English` / `Listening B2` / `Reading B2` ...) are understood; the EQF level
  (`EQF level 6`) gives the degree level when no degree is written.
- **Entries with the place after the dates** (`02/10/2023 – CURRENT Bacau`) and the title or school on
  the next line; school names split over two lines (`... University Of` / `Bacau - Faculty of ...`).
- Icon-font glyphs (phone / envelope / pin icons) are dropped, `(+40) 0745...` becomes `+40745...`, a
  skills block grouped by level (`PROFICIENT` / `Unity C# Git GitHub`) gives the separate skills, and
  the personal website is the one written in the contact block, not a project link.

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
- PDF glitches inside words (`P ress Officer`, a space the PDF puts between letters) are kept as they are.
- A skills line with no separators keeps only the skills from the dictionary
  (`Teamworking Fast Learner Team Player` gives `Teamworking`).
- Postal codes are recognised in the Romanian 6-digit form only (`116 33` in a Greek address is not).
