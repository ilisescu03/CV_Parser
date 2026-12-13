"""All regular expressions used by the parser.

Every pattern is compiled with re.VERBOSE so it can carry comments, and is
registered in `PATTERNS` with a description and examples (used by the CLI's
`regex` listing and by the tests).

Conventions
-----------
* Patterns expect text that went through `cv_parser.normalizer.normalize()`:
  ș/ț with comma below, plain spaces, no ligatures, one CV line per line.
* In VERBOSE mode whitespace is ignored, so a literal space is written `[ ]`.
  `[ ]` (not `\\s`) is used on purpose: matches must not run across lines.
* Large patterns are assembled from named building blocks with `_build()`,
  which replaces `<<NAME>>` placeholders (f-strings would clash with `{m,n}`).
* Python's `re` does not allow the same group name twice, so when a pattern has
  alternative forms they share one group by using lookaheads (see GPA, POSTAL_CODE).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

I, M, X = re.IGNORECASE, re.MULTILINE, re.VERBOSE


def _build(template: str, **parts: str) -> str:
    for name, value in parts.items():
        template = template.replace(f"<<{name}>>", value)
    if "<<" in template:
        raise ValueError(f"unfilled placeholder in pattern: {template}")
    return template


# =========================================================================== building blocks

# Letters, including Romanian and other Central/Western European diacritics.
UPPER = "A-ZÀ-ÖØ-ÞĂÂÎȘȚŞŢĀĄĆČĎĘĚŁŃŇŐŘŚŠŤŰŮŹŻŽ"
LOWER = "a-zß-öø-ÿăâîșțşţāąćčďęěłńňőřśšťűůźżž"

YEAR = r"(?:19|20)\d{2}"
DAY = r"(?:0?[1-9]|[12]\d|3[01])"
MONTH_NUM = r"(?:0?[1-9]|1[0-2])"

# English and Romanian month names, full or abbreviated, with an optional dot.
# Longer Romanian forms come first so "martie" is not cut to "mar".
MONTH_NAME = r"""
    (?:ianuarie|februarie|martie|aprilie|iunie|iulie|septembrie|octombrie|noiembrie|decembrie
      |january|february|march|april|june|july|august|september|october|november|december
      |jan|ian|feb|mar|apr|may|mai|jun|iun|jul|iul|aug|sept|sep|oct|nov|noi|dec
    )\.?(?![a-zăâîșț])
"""

# One date in any common CV notation (no bare year, see DATE_OR_YEAR).
DATE_PART = _build(r"""
    (?:
        (?:<<DAY>>[ ])?<<MONTH_NAME>>,?[ ]+<<YEAR>>            # [14] March 1998 · mar. 2023
      | <<MONTH_NAME>>[ ]+<<DAY>>,?[ ]+<<YEAR>>                 # March 14, 1998
      | <<DAY>>[./-]<<MONTH_NUM>>[./-]<<YEAR>>                  # 05.07.2001 · 23/11/1995
      | <<YEAR>>-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])      # 2001-07-05 (ISO)
      | <<MONTH_NUM>>[./-]<<YEAR>>                              # 03/2020 · 01.2020
      | <<YEAR>>[./-](?:0[1-9]|1[0-2])(?!\d)                    # 2021-03
    )
""", DAY=DAY, MONTH_NAME=MONTH_NAME, MONTH_NUM=MONTH_NUM, YEAR=YEAR)

DATE_OR_YEAR = _build(r"(?:<<DATE>>|<<YEAR>>)", DATE=DATE_PART, YEAR=YEAR)

# Open end of a period: "Present", "Current", "în prezent"...
PRESENT = r"""
    (?:present|current(?:ly)?|now|today|ongoing|to[ ]date
      |p[âa]n[ăa][ ]+(?:[îi]n[ ]+)?prezent|[îi]n[ ]+prezent|prezent|curent|acum|azi
    )(?![\w])
"""

# Separator between the two ends of a period.
RANGE_SEP = r"""
    (?:[ ]*(?:->|[-–—~→])[ ]*                                   # 2019 - 2021 · 2019–2021
      |[ ]+(?:to|till|until|p[âa]n[ăa][ ]+(?:[îi]n|la))[ ]+     # May 2020 to June 2021
    )
"""

LANGUAGE_NAMES = r"""
    (?:english|englez[ăa]|french|francez[ăa]|german[ăa]?|spanish|spaniol[ăa]|italian[ăa]?
      |romanian|rom[âa]n[ăa]|russian|rus[ăa]|portuguese|portughez[ăa]|chinese|chinez[ăa]|mandarin
      |japanese|japonez[ăa]|korean|coreean[ăa]|arabic|arab[ăa]|hungarian|maghiar[ăa]
      |ukrainian|ucrainean[ăa]|polish|polonez[ăa]|dutch|olandez[ăa]|swedish|suedez[ăa]
      |norwegian|norvegian[ăa]|danish|danez[ăa]|finnish|finlandez[ăa]|turkish|turc[ăa]
      |greek|greac[ăa]|czech|ceh[ăa]|bulgarian|bulgar[ăa]|serbian|s[âa]rb[ăa]|croatian|croat[ăa]
      |hebrew|ebraic[ăa]|hindi|latin|latin[ăa]
    )(?![\w])
"""

CEFR = r"[ABC][12]"
LANGUAGE_LEVEL_WORDS = r"""
    (?:native|mother[ ]tongue|bilingual|fluent|proficient|advanced|upper[- ]intermediate
      |intermediate|conversational|elementary|basic|beginner|working[ ]knowledge
      |nativ[ăa]?|matern[ăa]|fluent|avansat|mediu|intermediar|[îi]ncep[ăa]tor|bun|foarte[ ]bun
    )(?![\w])
"""

# Section headings (EN + RO), one named group per canonical section.
# Order matters: "languages" before "skills" so "Competențe lingvistice" is a language heading.
SECTION_KEYWORDS: dict[str, str] = {
    "summary": r"""(?:professional[ ]+)?summary|(?:professional[ ]+|personal[ ]+)?profile|about(?:[ ]+me)?
                   |(?:career[ ]+)?objectives?|despre[ ]+mine|profil(?:[ ]+profesional|[ ]+personal)?
                   |rezumat|obiective?(?:[ ]+profesionale?)?""",
    "contact": r"""contact(?:[ ]+(?:info(?:rmation)?|details))?|personal[ ]+(?:information|details|info|data)
                   |date[ ]+(?:personale|de[ ]+contact)|informa[țt]ii[ ]+personale""",
    "experience": r"""(?:(?:work|professional|employment|relevant|industry)[ ]+)?experience|work[ ]+history
                   |employment(?:[ ]+history)?|career[ ]+history
                   |experien[țt][ăae](?:[ ]+profesional[ăa]|[ ]+(?:de[ ]+)?munc[ăa])?|istoric[ ]+profesional""",
    "education": r"""education(?:[ ]+(?:and|&)[ ]+training)?|academic[ ]+(?:background|qualifications|history)
                   |studies|qualifications|educa[țt]i[ae](?:[ ]+(?:[șs]i|&)[ ]+formare)?|studii
                   |formare(?:[ ]+profesional[ăa])?""",
    "languages": r"""(?:foreign[ ]+)?languages?(?:[ ]+skills)?|limbi(?:[ ]+str[ăa]ine|[ ]+cunoscute|[ ]+moderne)?
                   |competen[țt]e[ ]+lingvistice""",
    "skills": r"""(?:technical[ ]+|core[ ]+|key[ ]+|it[ ]+|digital[ ]+|computer[ ]+|soft[ ]+|hard[ ]+
                      |personal[ ]+|other[ ]+|professional[ ]+|additional[ ]+)?skills
                   |competenc(?:i)?es|technologies|tech(?:nical)?[ ]+stack|abilit[ăa][țt]i
                   |competen[țt]e(?:[ ]+(?:tehnice|digitale|personale|profesionale|informatice))?|aptitudini""",
    "certifications": r"""certifications?|certificates|licen[sc]es(?:[ ]+(?:&|and)[ ]+certifications)?
                   |certific[ăa]ri|certificate|courses|cursuri|trainings?""",
    "projects": r"""(?:personal[ ]+|academic[ ]+|selected[ ]+|key[ ]+)?projects|proiecte(?:[ ]+personale)?""",
    "awards": r"""awards?|honou?rs|achievements|premii|distinc[țt]ii|realiz[ăa]ri""",
    "publications": r"""publications|publica[țt]ii""",
    "volunteering": r"""volunteer(?:ing|[ ]+experience)?|voluntariat""",
    "interests": r"""interests|hobbies|hobby-uri|interese|pasiuni""",
    "references": r"""references|referin[țt]e|recomand[ăa]ri""",
    "additional": r"""(?:additional|other)[ ]+information|informa[țt]ii[ ]+(?:suplimentare|adi[țt]ionale)
                   |alte[ ]+informa[țt]ii""",
}
SECTION_ALTERNATION = "|".join(f"(?P<{key}>{alts})" for key, alts in SECTION_KEYWORDS.items())
# The same keywords without named groups, for use inside other patterns.
SECTION_PLAIN = "|".join(f"(?:{alts})" for alts in SECTION_KEYWORDS.values())


# =========================================================================== 1. EMAIL

EMAIL = re.compile(r"""
    (?<![\w.%+-])                       # not in the middle of a longer token
    [A-Za-z0-9_%+-]                     # local part: no leading dot
    (?:[A-Za-z0-9._%+-]*[A-Za-z0-9_%+-])?   #   ...and no trailing dot
    @
    (?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+   # domain labels: example. / mail.example.
    [A-Za-z]{2,24}                      # top-level domain
    (?![A-Za-z0-9-])                    # stops before trailing punctuation: "x@y.com."
""", X)


# =========================================================================== 2. EMAIL_OBFUSCATED

# "at" / "dot" written as words or in brackets, to hide an address from bots.
_B_AT = r"[ ]*[\[({<][ ]*(?:at|arond|@)[ ]*[\])}>][ ]*"     # [at] (at) {at} <at> [@]
_B_DOT = r"[ ]*[\[({<][ ]*(?:dot|punct)[ ]*[\])}>][ ]*"     # [dot] (dot) (punct)
_W_AT = r"[ ]+(?:at|arond)[ ]+"                              # " at "
_W_DOT = r"[ ]+(?:dot|punct)[ ]+"                            # " dot "
_LABEL = r"[A-Za-z0-9-]+"
_TLD = r"[A-Za-z]{2,24}(?![\w-])"

EMAIL_OBFUSCATED = re.compile(_build(r"""
    (?<![\w.+-])
    [A-Za-z0-9][A-Za-z0-9._%+-]*                # user
    (?:
        <<B_AT>>(?:<<LABEL>>(?:<<B_DOT>>|<<W_DOT>>|\.))+<<TLD>>     # radu(at)example.net · a [at] b [dot] com
      | <<W_AT>>(?:<<LABEL>>(?:<<B_DOT>>|<<W_DOT>>))+<<TLD>>        # a at b dot com (plain " at " needs an
    )                                                              #   obfuscated dot too, so "Engineer at
""", B_AT=_B_AT, B_DOT=_B_DOT, W_AT=_W_AT, W_DOT=_W_DOT, LABEL=_LABEL, TLD=_TLD), X | I)  # Acme.io" is not an email


# =========================================================================== 3. PHONE

PHONE = re.compile(r"""
    (?<![\w+/.-])                               # not inside another number, word or date
    (?=(?:[ .()+-]*\d){9,15}(?![ .()-]*\d))     # 9 to 15 digits in total (E.164 max is 15)
    (?!(?:(?:19|20)\d{2}(?!\d)[ .,/–-]*){2,})   # not a list of years: "2018 2019 2020"
    (?!\d{1,3}(?:\.\d{1,3}){3}(?!\d))           # not an IP address
    (?:\+[ ]?)?                                 # optional international "+"
    (?:\(\+?[ ]?\d{1,5}\)|\d{1,5}+)              # first group, maybe in brackets: (0230) · (+40)
    (?:[ .-]?(?:\(\d{1,5}\)|\d{1,5}+)){1,7}     # more groups, one separator each; a group
                                                #   takes its whole digit run ("+40" is not "+4" "0")
    (?:[ ]*(?:ext\.?|extension|int\.?|interior|x)[ ]*\d{1,5})?   # extension
    (?!\d)
""", X | I)


# =========================================================================== 4. URL, LINKEDIN, GITHUB

_URL_CHAR = r"""[^\s<>"'|,;]"""
_URL_END = r"""[^\s<>"'|,;.:!?)\]]"""          # a URL does not end in punctuation

URL = re.compile(_build(r"""
    (?<![@\w./-])                                # not part of an email or a longer path
    (?:
        (?:https?|ftp)://<<C>>*<<E>>             # https://example.com/x
      | www\.<<C>>*<<E>>                         # www.example.com
      | (?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24}/(?:<<C>>*<<E>>)?
                                                 # bare domain WITH a path: github.com/user
    )                                            # (a bare "Node.js" or "ASP.NET" is not a URL)
""", C=_URL_CHAR, E=_URL_END), X | I)

LINKEDIN = re.compile(r"""
    (?<![\w-])
    (?:https?://)?(?:[a-z]{2,3}\.)?              # optional scheme and www. / ro. country prefix
    linkedin\.com/(?:in|pub)/
    (?P<handle>[\w%-]+)                          # profile slug, may be %-encoded
    /?
""", X | I)

GITHUB = re.compile(r"""
    (?<![\w-])
    (?:https?://)?(?:www\.)?github\.com/
    (?!(?:orgs|topics|features|about|pricing|login|join|settings|marketplace|explore|sponsors
        |collections|events|apps|enterprise|search|notifications|site|contact|trending)(?![\w-]))
    (?P<handle>[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38})   # GitHub username rules
    (?![\w-])
""", X | I)


# =========================================================================== 5. DATE

DATE = re.compile(_build(r"""
    (?<![\w./-])
    <<DATE>>
    (?![\w]|[./-]\d)
""", DATE=DATE_PART), X | I)


# =========================================================================== 6. DATE_RANGE

DATE_RANGE = re.compile(_build(r"""
    (?<![\w./-])
    (?P<start><<DATE_OR_YEAR>>)
    <<SEP>>
    (?P<end><<DATE_OR_YEAR>>|<<PRESENT>>)
    (?![\w]|[./-]\d)
""", DATE_OR_YEAR=DATE_OR_YEAR, SEP=RANGE_SEP, PRESENT=PRESENT), X | I)


# =========================================================================== 7. SECTION_HEADER

SECTION_HEADER = re.compile(_build(r"""
    ^[ ]*
    (?![•*▪■◦‣·-][^:\n]*:[ ]*\S)              # "• Tech Stack: Unity" is a list item, not a heading
    (?:(?:\d{1,2}|[IVX]{1,4})[.)][ ]*)?        # numbering: "1. " · "II) "
    (?:[-–—=•*▪■#]+[ ]*)?                     # decoration: "== " · "• "
    (?:<<SECTIONS>>)
    [ ]*(?:[-–—=•*▪■#]+[ ]*)?
    (?::[ ]*(?P<inline>.*?))?                  # "Skills: Python, Go" -> inline content
    [ ]*$
""", SECTIONS=SECTION_ALTERNATION), X | I | M)


# =========================================================================== 8. NAME

_NAME_CORE = _build(r"[<<U>>](?:'[<<U>>])?(?:[<<L>>]+(?:[<<U>>][<<L>>]+)?|[<<U>>]+)", U=UPPER, L=LOWER)
_NAME_WORD = _build(r"<<C>>(?:-<<C>>)?", C=_NAME_CORE)            # Ana-Maria · POPESCU · O'Brien · McDonald
_NAME_PARTICLE = r"(?:van|von|de|da|del|der|den|di|du|la|le|dos|das|bin|al)"
_NAME_INITIAL = _build(r"[<<U>>]\.", U=UPPER)

# Words that show a capitalised line is a title, organisation or label rather than a person.
_NOT_NAME_WORDS = r"""
    curriculum|vitae|resume|résumé|cv|europass|portfolio
    |engineer|developer|programmer|programator|manager|designer|analyst|consultant|intern(?:ship)?
    |student|director|specialist|architect|tester|inginer|profesor|teacher|lecturer|administrator
    |senior|junior|lead|head|team|software|data|science|computer|project|stagiar
    |universit\w*|facult\w*|college|school|liceul|academy|academia|institut\w*
    |srl|ltd|inc|gmbh|llc|sa|limited|company|corporation|technologies|solutions|systems|group
    |street|strada|address|adresa|phone|telefon|email|e-mail
"""

NAME = re.compile(_build(r"""
    ^[ ]*
    (?i:(?:full[ ]+)?name|nume(?:[ ]+(?:[șs]i[ ]+)?prenume|[ ]+complet)?|prenume[ ]+[șs]i[ ]+nume)?
    (?:(?<=\w)[ ]*[:|][ ]*)?                       # optional label: "Name: " · "Nume | "
    (?!(?i:<<SECTIONS>>)[ ]*:?[ ]*$)               # not a section heading
    (?!.*(?i:\b(?:<<STOP>>)\b))                    # not a title / organisation / label
    (?P<name>
        <<WORD>>
        (?:[ ]+(?:<<INITIAL>>|<<PARTICLE>>|<<WORD>>)){1,4}
    )
    [ ]*$
""", SECTIONS=SECTION_PLAIN, STOP=_NOT_NAME_WORDS, WORD=_NAME_WORD,
    INITIAL=_NAME_INITIAL, PARTICLE=_NAME_PARTICLE), X | M)


# =========================================================================== 9. DEGREE

DEGREE = re.compile(r"""
    (?<![\w.])
    (?:
        (?P<doctorate>Ph\.?[ ]?D\.?|Doctorate|Doctoral|Doctorat(?:ul)?|Dr\.[ ]?Ing\.)
      | (?P<master>Master(?:'s|at|atul|ul)?|M\.?[ ]?Sc\.?|M\.[ ]?Eng\.|MEng|M\.[ ]?A\.|M\.[ ]?S\.|MBA|Magistru|(?-i:MA|MSc))
      | (?P<bachelor>Diplom[ăa][ ]+de[ ]+(?:licen[țt][ăa]|inginer)|Bachelor(?:'s)?|B\.?[ ]?Sc\.?
                     |B\.[ ]?Eng\.|BEng|B\.[ ]?A\.|B\.[ ]?S\.|Licen[țt][ăa]|Inginer|(?-i:BA|BSc))
      | (?P<highschool>Diplom[ăa][ ]+de[ ]+bacalaureat|High[ -]?School(?:[ ]+Diploma)?
                     |Baccalaureate|Bacalaureat|A[ -]Levels?)
    )
    (?![\w])
""", X | I)


# =========================================================================== 10. GPA

GPA = re.compile(r"""
    (?:
        (?<![\w])(?:c?gpa|grade[ ]+point[ ]+average|final[ ]+grade|average[ ]+grade|average
                   |media(?:[ ]+general[ăa]|[ ]+final[ăa])?|medie|nota(?:[ ]+final[ăa])?)
        [ ]*[:=-]?[ ]*                                     # keyword form: "GPA: 3.8"
      | (?<![\w.,/])(?=\d{1,2}[.,]\d{1,2}[ ]*/[ ]*(?:4|5|10|100)(?:[.,]0+)?(?![\d.,]))
                                                           # or a bare "9.45/10" (scale required)
    )
    (?P<value>\d{1,2}(?:[.,]\d{1,3})?)
    (?:[ ]*/[ ]*(?P<scale>\d{1,3}(?:[.,]\d{1,2})?))?
    (?![\d])
""", X | I)


# =========================================================================== 11. LANGUAGE_LEVEL / MOTHER_TONGUE

LANGUAGE_LEVEL = re.compile(_build(r"""
    (?<![\w])
    (?P<language><<LANGS>>)
    [ ]*(?:[:|,–—-][ ]*|\([ ]*)?                  # English: C1 · English – C1 · English (C1) · English | C1
    (?:(?:level|nivel(?:ul)?)[ ]*:?[ ]*)?          # "level C1"
    (?P<level>
        <<CEFR>>(?:[ ]*[/–-][ ]*<<CEFR>>)?         # C1 · C1/C2 · B2-C1
      | <<WORDS>>
    )
    (?![\w])
    (?:[ ]*\))?                                    # closing bracket of "English (C1)"
""", LANGS=LANGUAGE_NAMES, CEFR=CEFR, WORDS=LANGUAGE_LEVEL_WORDS), X | I)

MOTHER_TONGUE = re.compile(_build(r"""
    (?<![\w])
    (?:limba[ ]+matern[ăa]|limbi[ ]+materne|limb(?:a|i)[ ]+matern(?:[ăa]|e)[ ]*\(e\)
      |mother[ ]+tongue(?:s|\(s\))?|native[ ]+languages?|first[ ]+language)
    [ ]*[:|–-]?[ ]*
    (?P<language><<LANGS>>(?:[ ]*(?:,|;|\band\b|\b[șs]i\b)[ ]*<<LANGS>>)*)   # one or more: "Greek, English"
""", LANGS=LANGUAGE_NAMES), X | I)


# =========================================================================== 12. DOB

DOB = re.compile(_build(r"""
    (?<![\w])
    (?:date[ ]+of[ ]+birth|birth[ ]*date|birthday|d\.?o\.?b\.?|born(?:[ ]+on)?
      |data[ ]+(?:na[șs]terii|de[ ]+na[șs]tere)|n[ăa]scut[ăa]?(?:[ ]+(?:la|[îi]n|pe))?(?:[ ]+data[ ]+de)?
    )
    [ ]*[:|-]?[ ]*
    (?P<date><<DATE>>)
    (?![\w]|[./-]\d)
""", DATE=DATE_PART), X | I)


# =========================================================================== 13. POSTAL_CODE / ADDRESS

POSTAL_CODE = re.compile(_build(r"""
    (?:
        (?<![\w])(?:cod(?:ul)?[ ]+po[șs]tal|postal[ ]+code|post[ ]?code|zip(?:[ ]+code)?|c\.p\.)[ ]*[:]?[ ]*
      | (?<![\w.,/+-])(?=\d{6}[ ,]+(?-i:[<<U>>][<<L>>]+))  # or 6 digits followed by a capitalised city
    )
    (?P<code>\d{6})                                       # Romanian postal codes have 6 digits
    (?!\d)
""", U=UPPER, L=LOWER), X | I)

ADDRESS = re.compile(_build(r"""
    (?<![\w])
    (?:
        (?:str(?:ada)?|bd|b-dul|bulevardul|calea|aleea|[șs]os(?:eaua)?|pia[țt]a|splaiul|intrarea)
        (?:\.[ ]*|[ ]+)                                  # "Str. X" · "Str.X" · "Strada X"
        [<<U>><<L>>0-9][^\n|]{2,100}                     # "Str. Universității nr. 13, bl. A2..."
      | \d{1,5}(?:[-–/]\d{1,5})?[a-z]?[ ]+(?-i:[<<U>>][<<L>>]+[ ]+){1,3}
        (?:street|st|avenue|ave|road|rd|lane|boulevard|blvd|drive|dr)\.?(?![\w])[^\n|]{0,80}
                                                          # "221 Baker Street, London" · "14-16 Harbour St"
    )
""", U=UPPER, L=LOWER), X | I)


# =========================================================================== 14. DRIVING_LICENSE

_LICENCE_CAT = r"(?-i:AM|A1|A2|A|B1|BE|B|C1E|C1|CE|C|D1E|D1|DE|D|Tr|Tb|Tv)"   # case-sensitive: "a" is a word

DRIVING_LICENSE = re.compile(_build(r"""
    (?<![\w])
    (?:driving[ ]+licen[cs]e|driver'?s[ ]+licen[cs]e|permis(?:[ ]+de[ ]+conducere|[ ]+auto)?)
    [ ]*(?:[:–|▪•-][ ]*)?
    (?:categor(?:y|ies|ia|iile|ii)[ ]*[:]?[ ]*)?
    (?P<categories><<CAT>>(?:[ ]*(?:,|/|&|\band\b|\b[șs]i\b)[ ]*<<CAT>>)*)
    (?![\w])
""", CAT=_LICENCE_CAT), X | I)


# =========================================================================== 15. SKILLS_SPLIT

# Separators between items of a skills list. "/" splits only with spaces around it,
# so "CI/CD" stays one item; "." never splits, so ".NET" and "Node.js" survive.
SKILLS_SPLIT = re.compile(r"""
    [ ]*
    (?:
        [,;•·▪●■◦|\n]                # list punctuation and bullets
      | [ ]/[ ]                      # " / "
      | [ ][-–—][ ]                  # " - " (a hyphen inside a word does not split)
      | [ ]+(?:and|[șs]i)[ ]+        # "Python and Go" · "Java și Kotlin"
    )
    [ ]*
""", X | I)


# =========================================================================== 16. YEARS_EXPERIENCE

YEARS_EXPERIENCE = re.compile(r"""
    (?<![\w.])
    (?P<years>\d{1,2}(?:[.,]5)?)[ ]*\+?[ ]*
    (?:years?|yrs?\.?|ani)
    (?:[ ]+(?:of|de))?
    [ ]+(?:(?:professional|relevant|work|industry|hands-on)[ ]+)?
    (?:experience|experien[țt][ăa])
""", X | I)


# =========================================================================== 17-19. entry hints

# Used to decide which half of "Title – Company" / "Company | Title" is which.
JOB_TITLE_HINT = re.compile(r"""
    (?<![\w])
    (?:developer|engineer|programmer|programator|dezvoltator|manager|designer|analyst|analist
      |consultant|intern|internship|stagiar|tester|architect|arhitect|specialist|administrator
      |lead|director|tutor|teacher|profesor|lecturer|assistant|asistent|technician|tehnician
      |scientist|researcher|cercet[ăa]tor|officer|coordinator|coordonator|inginer|operator
      |freelancer?|(?-i:CTO|CEO|CFO|COO|QA)
    )(?![\w])
""", X | I)

COMPANY_HINT = re.compile(r"""
    (?<![\w])
    (?:(?-i:S\.?R\.?L\.?|S\.?A\.?|SRL|Ltd\.?|LLC|GmbH|Inc\.?|Corp\.?|PFA|ONG|NGO)
      |limited|corporation|company|group|systems|technologies|solutions|labs?|studio|agency
      |bank|banca|consulting|partners|holding|universit\w*|facult\w*|college|institut\w*
    )(?![\w])
""", X | I)

INSTITUTION = re.compile(r"""
    (?<![\w])
    (?:universit\w*|facult\w*|college|colegiul|school|[șs]coala|liceul|lyceum|high[ ]school
      |academ\w*|institut\w*|politehnic\w*|polytechnic
    )(?![\w])
""", X | I)


# =========================================================================== 20. NICE_TO_HAVE (job descriptions)

# Marks the optional part of a job description: skills after it are a bonus, not a requirement.
NICE_TO_HAVE = re.compile(r"""
    (?<![\w])
    (?:nice[ -]to[ -]have|good[ ]to[ ]have|preferred|bonus(?:[ ]points)?|(?:is|would[ ]be)[ ]an?[ ](?:plus|advantage)
      |a[ ]plus|optional|reprezint[ăa][ ]un[ ]avantaj|constituie[ ]un[ ]avantaj|(?:ar[ ]fi|este)[ ]un[ ]plus
      |de[ ]dorit|op[țt]ional
    )(?![\w])
""", X | I)


# =========================================================================== registry

@dataclass(frozen=True)
class PatternSpec:
    name: str
    regex: re.Pattern
    description: str
    examples: tuple[str, ...] = field(default_factory=tuple)


PATTERNS: dict[str, PatternSpec] = {
    spec.name: spec
    for spec in (
        PatternSpec("EMAIL", EMAIL, "Email addresses",
                    ("john.carter+jobs@example.com", "MIHAI.DUMITRESCU@EXAMPLE.COM")),
        PatternSpec("EMAIL_OBFUSCATED", EMAIL_OBFUSCATED, "Emails hidden as 'name [at] domain [dot] com'",
                    ("radu.andrei [at] example [dot] com", "radu(at)example.net")),
        PatternSpec("PHONE", PHONE, "Phone numbers (RO and international), not years or dates",
                    ("+40 (21) 555-0123 ext. 12", "0745.123.456")),
        PatternSpec("URL", URL, "Web links, with or without https:// (bare domains need a path)",
                    ("https://github.com/jcarter-dev", "example.com/radu-portfolio/")),
        PatternSpec("LINKEDIN", LINKEDIN, "LinkedIn profile links; captures the handle",
                    ("linkedin.com/in/john-carter-dev",)),
        PatternSpec("GITHUB", GITHUB, "GitHub profile links; captures the user, skips /orgs, /topics...",
                    ("https://github.com/elena-ux",)),
        PatternSpec("DATE", DATE, "Single dates: 03/2020, 2021-03, Mar 2020, martie 2020, 14 March 1998",
                    ("mar. 2023", "05.07.2001")),
        PatternSpec("DATE_RANGE", DATE_RANGE, "Periods: start - end, end can be Present / Prezent",
                    ("Jan 2022 – Present", "2019 - 2021", "01.2020 – în prezent")),
        PatternSpec("SECTION_HEADER", SECTION_HEADER, "Section headings in English and Romanian",
                    ("WORK EXPERIENCE", "Educație și formare", "Skills: Python, Go")),
        PatternSpec("NAME", NAME, "A line that is a person's name (2-5 words, diacritics, hyphens)",
                    ("Ana-Maria POPESCU", "John A. Carter")),
        PatternSpec("DEGREE", DEGREE, "Degree type: bachelor / master / doctorate / high school",
                    ("B.Sc. Computer Science", "Licență în Calculatoare")),
        PatternSpec("GPA", GPA, "Grades: GPA 3.8/4.0, Media: 9,45, 8.90/10",
                    ("GPA: 3.8/4.0", "Media: 9,45")),
        PatternSpec("LANGUAGE_LEVEL", LANGUAGE_LEVEL, "Language with CEFR or descriptive level",
                    ("English – C1", "Franceză (B1)", "Spanish | fluent")),
        PatternSpec("MOTHER_TONGUE", MOTHER_TONGUE, "Native language stated before the language name",
                    ("Limba maternă: română",)),
        PatternSpec("DOB", DOB, "Date of birth with its label",
                    ("Date of birth: 14 March 1998", "Data nașterii: 05.07.2001")),
        PatternSpec("POSTAL_CODE", POSTAL_CODE, "Romanian 6-digit postal codes",
                    ("720229 Suceava", "Cod poștal: 720229")),
        PatternSpec("ADDRESS", ADDRESS, "Street addresses (Str., Bd., Calea... or '221 Baker Street')",
                    ("Str. Universității nr. 13, bl. A2, ap. 4",)),
        PatternSpec("DRIVING_LICENSE", DRIVING_LICENSE, "Driving licence categories",
                    ("Driving licence: B", "Permis de conducere categoria B, BE")),
        PatternSpec("SKILLS_SPLIT", SKILLS_SPLIT, "Separators of a skills list (keeps C++, .NET, CI/CD)",
                    ("Docker • Kubernetes", "PostgreSQL / Redis")),
        PatternSpec("YEARS_EXPERIENCE", YEARS_EXPERIENCE, "Stated experience: '5+ years of experience'",
                    ("5+ years of experience", "3 ani de experiență")),
        PatternSpec("JOB_TITLE_HINT", JOB_TITLE_HINT, "Words that mark a job title (to tell it from the company)",
                    ("Senior Software Engineer", "Programator Junior")),
        PatternSpec("COMPANY_HINT", COMPANY_HINT, "Words that mark a company (SRL, Ltd., Systems...)",
                    ("Bucovina Soft SRL", "Northwind Analytics Ltd.")),
        PatternSpec("INSTITUTION", INSTITUTION, "Words that mark a school or university",
                    ("Universitatea Ștefan cel Mare", "Liceul Teoretic")),
        PatternSpec("NICE_TO_HAVE", NICE_TO_HAVE, "Job descriptions: start of the optional skills",
                    ("Nice to have: Go", "Constituie un avantaj: Docker")),
    )
}
