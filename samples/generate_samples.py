"""Generate the sample CVs used by the tests and the demo.

Run from the project root:
    python samples/generate_samples.py

All people, companies and contact details below are fictional.
Each sample deliberately exercises edge cases listed in IMPLEMENTATION_PLAN.md §7.
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.shared import Pt
from fpdf import FPDF

OUT = Path(__file__).resolve().parent
FONT_DIR = Path("C:/Windows/Fonts")
FONT_CANDIDATES = [
    (FONT_DIR / "arial.ttf", FONT_DIR / "arialbd.ttf"),
    (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
     Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
    (Path("/Library/Fonts/Arial Unicode.ttf"), Path("/Library/Fonts/Arial Unicode.ttf")),
]


# --------------------------------------------------------------------------- PDF helpers

class CVPdf(FPDF):
    """FPDF with a Unicode font so Romanian diacritics render."""

    def __init__(self) -> None:
        super().__init__(format="A4")
        regular, bold = next(((r, b) for r, b in FONT_CANDIDATES if r.exists() and b.exists()), (None, None))
        if regular is None:
            raise SystemExit("No Unicode TTF font found; edit FONT_CANDIDATES in generate_samples.py.")
        self.add_font("Body", "", str(regular))
        self.add_font("Body", "B", str(bold))
        self.set_auto_page_break(auto=True, margin=15)
        self.add_page()

    def text_line(self, text: str, size: int = 11, bold: bool = False, gap: float = 0) -> None:
        self.set_font("Body", "B" if bold else "", size)
        self.multi_cell(0, size * 0.55, text, new_x="LMARGIN", new_y="NEXT")
        if gap:
            self.ln(gap)

    def heading(self, text: str) -> None:
        self.ln(3)
        self.text_line(text, size=13, bold=True, gap=1)


# --------------------------------------------------------------------------- 1. English PDF

def make_en_pdf() -> None:
    pdf = CVPdf()
    pdf.text_line("John A. Carter", size=20, bold=True, gap=2)
    pdf.text_line("Email: john.carter+jobs@example.com  |  Phone: +44 20 7946 0958")
    pdf.text_line("linkedin.com/in/john-carter-dev  |  https://github.com/jcarter-dev  |  www.johncarter.example.com")
    pdf.text_line("Date of birth: 14 March 1998  |  Driving licence: B")

    pdf.heading("PROFESSIONAL SUMMARY")
    pdf.text_line("Backend developer with 5+ years of experience building REST APIs and data pipelines.")

    pdf.heading("WORK EXPERIENCE")
    pdf.text_line("Senior Software Engineer at Northwind Analytics Ltd.", bold=True)
    pdf.text_line("Jan 2022 – Present")
    pdf.text_line("- Designed microservices in Python (FastAPI) and Go; cut p95 latency by 40%.")
    pdf.text_line("- Migrated CI/CD from Jenkins to GitHub Actions.", gap=2)
    pdf.text_line("Software Developer – Contoso Systems", bold=True)
    pdf.text_line("06/2019 - 12/2021")
    pdf.text_line("- Maintained a C# / ASP.NET Core platform with 200k monthly users.")
    pdf.text_line("Part-time Tutor, City College (overlapping role)", bold=True)
    pdf.text_line("September 2020 to June 2021")

    pdf.heading("EDUCATION")
    pdf.text_line("B.Sc. Computer Science, University of Manchester", bold=True)
    pdf.text_line("2016 – 2019   |   GPA: 3.8/4.0")

    pdf.heading("SKILLS")
    pdf.text_line("Python, Go, C#, C++, SQL; Docker • Kubernetes • AWS | PostgreSQL / Redis, Node.js, .NET")

    pdf.heading("LANGUAGES")
    pdf.text_line("English – native")
    pdf.text_line("French (B2), German: A2")

    pdf.heading("CERTIFICATIONS")
    pdf.text_line("AWS Certified Developer – Associate (2023)")
    pdf.output(str(OUT / "cv_en.pdf"))


# --------------------------------------------------------------------------- 2. Romanian PDF (two-column header)

def make_ro_pdf() -> None:
    pdf = CVPdf()
    # Two-column header: name on the left, contact block on the right (tests text-order robustness).
    top = pdf.get_y()
    pdf.set_font("Body", "B", 18)
    pdf.cell(95, 10, "Ana-Maria POPESCU")
    pdf.set_xy(110, top)
    pdf.set_font("Body", "", 10)
    pdf.multi_cell(90, 5, "Tel: 0745.123.456\nE-mail: ana.popescu@example.ro\n"
                          "Str. Universității nr. 13, bl. A2, ap. 4\n720229 Suceava, România",
                   new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    # Cedilla diacritics (ş, ţ) on purpose: older Romanian documents use them instead of ș, ț.
    pdf.text_line("Data naşterii: 05.07.2001   |   Permis de conducere categoria B, BE")

    pdf.heading("Experienţă profesională")
    pdf.text_line("Programator Junior – Bucovina Soft SRL", bold=True)
    pdf.text_line("mar. 2023 – Prezent")
    pdf.text_line("Dezvoltare aplicaţii web în Java (Spring Boot) şi Angular.", gap=2)
    pdf.text_line("Stagiar dezvoltare software, Tech Nord SA", bold=True)
    pdf.text_line("iulie 2022 - septembrie 2022")
    pdf.text_line("Testare automată cu Python şi Selenium.")

    pdf.heading("Educaţie şi formare")
    pdf.text_line("Licenţă în Calculatoare, Universitatea Ştefan cel Mare din Suceava", bold=True)
    pdf.text_line("2019 – 2023   |   Media: 9,45")
    pdf.text_line("Liceul Teoretic „Mihai Eminescu”, profil Matematică-Informatică", bold=True)
    pdf.text_line("2015 - 2019")

    pdf.heading("Competenţe")
    pdf.text_line("Java; Spring Boot; Angular; TypeScript; MySQL; Git; Docker; Linux")

    pdf.heading("Limbi străine")
    pdf.text_line("Engleză – C1")
    pdf.text_line("Franceză (B1)")
    pdf.text_line("Limba maternă: română")
    pdf.output(str(OUT / "cv_ro.pdf"))


# --------------------------------------------------------------------------- 3. DOCX built from tables

def make_docx_tables() -> None:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    doc.add_heading("Curriculum Vitae", level=0)  # must NOT be taken as the candidate's name

    contact = doc.add_table(rows=4, cols=2)
    contact.style = "Table Grid"
    rows = [
        ("Name", "Mihai-Ionuţ Dumitrescu"),
        ("E-mail", "MIHAI.DUMITRESCU@EXAMPLE.COM"),
        ("Phone", "(0230) 524 801 / 0040 722 000 111"),
        ("Website", "https://mihaid.example.dev/"),
    ]
    for row, (key, value) in zip(contact.rows, rows):
        row.cells[0].text, row.cells[1].text = key, value

    doc.add_heading("1. Work Experience", level=1)
    exp = doc.add_table(rows=3, cols=3)
    exp.style = "Table Grid"
    for cell, text in zip(exp.rows[0].cells, ("Period", "Position", "Company")):
        cell.text = text
    for cell, text in zip(exp.rows[1].cells, ("2021-03 — now", "Data Engineer", "Fabrikam Data SRL")):
        cell.text = text
    for cell, text in zip(exp.rows[2].cells, ("2019-2021", "QA Engineer", "Litware Inc.")):
        cell.text = text

    doc.add_heading("2. Education", level=1)
    doc.add_paragraph("M.Sc. in Data Science — Universitatea Politehnica Bucureşti, 2019 – 2021")
    doc.add_paragraph("Inginer, Facultatea de Automatică şi Calculatoare, 2015 – 2019, media 8.90/10")

    doc.add_heading("3. Skills", level=1)
    doc.add_paragraph("Python · Pandas · PySpark · SQL · Power BI · Airflow · C++")

    doc.add_heading("4. Languages", level=1)
    lang = doc.add_table(rows=2, cols=2)
    lang.style = "Table Grid"
    lang.rows[0].cells[0].text, lang.rows[0].cells[1].text = "English", "C1/C2"
    lang.rows[1].cells[0].text, lang.rows[1].cells[1].text = "Spanish", "fluent"

    doc.save(str(OUT / "cv_tables.docx"))


# --------------------------------------------------------------------------- 4. Europass-style HTML

HTML_CV = """<!DOCTYPE html>
<html lang="ro">
<head>
  <meta charset="utf-8">
  <title>Europass CV - Elena Ionescu</title>
  <style>body { font-family: sans-serif; } .hidden { display:none }</style>
  <script>var tracking = "not-an-email@tracker.example.com";</script>
</head>
<body>
  <header>
    <h1>Elena&nbsp;Ionescu</h1>
    <ul class="contact">
      <li>E-mail: <a href="mailto:elena.ionescu@example.org">elena.ionescu@example.org</a></li>
      <li>Telefon: <a href="tel:+40-264-555-019">+40&nbsp;264&nbsp;555&nbsp;019</a></li>
      <li>LinkedIn: <a href="https://www.linkedin.com/in/elena-ionescu-ux/">linkedin.com/in/elena-ionescu-ux</a></li>
      <li>GitHub: <a href="https://github.com/elena-ux">github.com/elena-ux</a>
          (see also <a href="https://github.com/orgs/some-org">github.com/orgs/some-org</a>)</li>
      <li>Data na&#537;terii: 23/11/1995</li>
      <li>Adresa: Bd. Eroilor nr. 7, 400129 Cluj-Napoca</li>
    </ul>
  </header>

  <section>
    <h2>Experien&#539;a profesional&#259;</h2>
    <article>
      <h3>UX Designer &amp; Front-end Developer</h3>
      <p><strong>Adatum Creative SRL</strong> &mdash; <time>01.2020</time> &ndash; <time>&#238;n prezent</time></p>
      <p>Prototipuri &#238;n Figma, implementare React &#537;i TypeScript.</p>
    </article>
    <article>
      <h3>Web Developer</h3>
      <p><strong>Proseware Web</strong> &mdash; feb. 2017 &ndash; dec. 2019</p>
    </article>
  </section>

  <section>
    <h2>Educa&#539;ie &#537;i formare</h2>
    <p>Master &#238;n Interac&#539;iune Om-Calculator, Universitatea Babe&#537;-Bolyai, 2017 &ndash; 2019</p>
    <p>Licen&#539;&#259;, Facultatea de Matematic&#259; &#537;i Informatic&#259;, 2014 &ndash; 2017</p>
  </section>

  <section>
    <h2>Competen&#539;e digitale</h2>
    <ul><li>HTML</li><li>CSS</li><li>JavaScript</li><li>React</li><li>Figma</li><li>Node.js</li></ul>
  </section>

  <section>
    <h2>Limbi str&#259;ine</h2>
    <table>
      <tr><th>Limba</th><th>Nivel</th></tr>
      <tr><td>Englez&#259;</td><td>C2</td></tr>
      <tr><td>German&#259;</td><td>B1</td></tr>
    </table>
  </section>
</body>
</html>
"""


def make_html() -> None:
    (OUT / "cv_europass.html").write_text(HTML_CV, encoding="utf-8")


# --------------------------------------------------------------------------- 5. Messy plain text

# Built with escapes so the odd characters survive editors that "fix" them:
#   \u00a0 non-breaking space, \u200b zero-width space, \ufb01 / \ufb02 ligatures,
#   \u2013 en dash, \u2014 em dash, \u015f / \u0163 cedilla diacritics.
MESSY_TXT = (
    "CURRICULUM VITAE\n"
    "\n"
    "RADU\u00a0Andrei-Cosmin\n"
    "radu.andrei [at] example [dot] com  ·  backup: radu(at)example.net\n"
    "Mobile: 0722 123 456 ; Work: +40 (21) 555-0123 ext. 12\n"
    "Not a phone: 2018 2019 2020 2021\n"
    "Portfolio: example.com/radu-portfolio/\u200b\n"
    "\n"
    "Experience:\n"
    "Full-stack devel-\n"
    "oper @ Tailspin Toys  (May 2020 \u2014 Current)\n"
    "Built a con\ufb01guration service and a work\ufb02ow engine in Node.js.\n"
    "Junior Developer, Wingtip SRL   2018\u20132020\n"
    "\n"
    "EDUCATION\n"
    "Ph.D. candidate, Universitatea Tehnic\u0103 din Cluj-Napoca (2021 - prezent)\n"
    "B.Eng., Universitatea \u015etefan cel Mare Suceava, 2014-2018\n"
    "\n"
    "Skills: C++, C#, ASP.NET Core, .NET, Node.js, SQL/NoSQL, Git\n"
    "\n"
    "Languages: English (C1); Italian - B2; Romanian: native\n"
)


def make_messy_txt() -> None:
    (OUT / "cv_messy.txt").write_text(MESSY_TXT, encoding="utf-8")


# --------------------------------------------------------------------------- 7. Job description (for --match)

JOB_TXT = (
    "Backend Developer (Python) - fictional job description used for the demo\n"
    "\n"
    "Requirements:\n"
    "- 3+ years of professional experience building web services\n"
    "- Bachelor's degree in Computer Science or a similar field\n"
    "- Python with FastAPI or Django, PostgreSQL, Docker and Kubernetes\n"
    "- Experience with AWS and CI/CD pipelines\n"
    "- English \u2013 B2 or higher\n"
    "\n"
    "Nice to have: Go, Redis, Terraform, GraphQL\n"
)


def make_job() -> None:
    # In a sub-folder so `batch samples` does not take it for a CV.
    (OUT / "jobs").mkdir(exist_ok=True)
    (OUT / "jobs" / "job_backend.txt").write_text(JOB_TXT, encoding="utf-8")


# --------------------------------------------------------------------------- 6. "Scanned" PDF (no text layer)

def make_empty_pdf() -> None:
    pdf = CVPdf()
    # Only graphics, no text: simulates a scanned CV so the parser can warn instead of crashing.
    pdf.set_fill_color(200, 200, 200)
    for i in range(12):
        pdf.rect(20, 20 + i * 12, 170 - (i % 3) * 30, 6, style="F")
    pdf.output(str(OUT / "cv_scanned.pdf"))


def main() -> None:
    makers = [make_en_pdf, make_ro_pdf, make_docx_tables, make_html, make_messy_txt, make_empty_pdf, make_job]
    for make in makers:
        make()
    for f in sorted(OUT.iterdir()):
        if f.suffix in {".pdf", ".docx", ".html", ".txt"}:
            print(f"  {f.name:20} {f.stat().st_size:>7} bytes")


if __name__ == "__main__":
    main()
