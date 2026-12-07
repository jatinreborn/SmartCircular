"""Conservative rule-based candidate extraction; all outputs require administrator review."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

BRANCH_ALIASES = {
    "CSE": ("CSE", "COMPUTER SCIENCE", "COMPUTER SCIENCE AND ENGINEERING"),
    "ECE": ("ECE", "ELECTRONICS AND COMMUNICATION"),
    "EEE": ("EEE", "ELECTRICAL AND ELECTRONICS"),
    "MECHANICAL": ("MECHANICAL",),
    "CIVIL": ("CIVIL",),
    "ISE": ("ISE", "INFORMATION SCIENCE"),
}
# Include common college-circular wording, not only scholarship documents.
DOCUMENT_TERMS = {
    "project report": "Project report",
    "presentation slides": "Presentation slides",
    "working demonstration": "Working demonstration",
    "working demo": "Working demonstration",
    "project demonstration": "Project demonstration",
    "marks card": "Marks card",
    "mark sheet": "Mark sheet",
    "income certificate": "Income certificate",
    "caste certificate": "Caste certificate",
    "aadhaar": "Aadhaar card",
    "aadhar": "Aadhaar card",
    "photo": "Photograph",
    "passport size photograph": "Passport-size photograph",
    "bonafide": "Bonafide certificate",
    "bank passbook": "Bank passbook",
    "resume": "Resume",
    "id card": "College ID card",
    "identity card": "College ID card",
    "fee receipt": "Fee receipt",
    "application form": "Application form",
    "hall ticket": "Hall ticket",
}
ACTION_WORDS = ("submit", "apply", "register", "upload", "fill", "complete", "attend", "bring", "report")
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DATE_PATTERN = re.compile(
    rf"\\b(?:\\d{{1,2}}[/-]\\d{{1,2}}[/-]\\d{{2,4}}|\\d{{1,2}}\\s+{MONTH}[, ]+\\d{{2,4}})\\b",
    re.I,
)


@dataclass
class CandidateDate:
    value: date | None
    kind: str
    source_text: str
    confidence: str


@dataclass
class StructuredExtraction:
    title: str | None
    branches: list[str] = field(default_factory=list)
    semesters: list[int] = field(default_factory=list)
    minimum_cgpa: float | None = None
    exclusions: list[str] = field(default_factory=list)
    documents: list[tuple[str, str]] = field(default_factory=list)
    actions: list[tuple[str, str]] = field(default_factory=list)
    dates: list[CandidateDate] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    source_text: str = ""


def extract_candidates(text: str) -> StructuredExtraction:
    clean = " ".join(text.split())
    sentences = _sentences(text)
    title = next((s.strip()[:255] for s in sentences if len(s.strip()) > 8), None)

    branches = [
        key for key, aliases in BRANCH_ALIASES.items()
        if any(re.search(rf"\\b{re.escape(alias)}\\b", clean, re.I) for alias in aliases)
    ]
    semesters = sorted({int(v) for v in re.findall(r"\\b(?:semester|sem)\\s*(\\d)\\b", clean, re.I)})
    range_match = re.search(r"\\b(?:semester|sem)\\s*(\\d)\\s*(?:to|-|–)\\s*(\\d)\\b", clean, re.I)
    if range_match:
        semesters = sorted(set(semesters).union(range(int(range_match.group(1)), int(range_match.group(2)) + 1)))

    cgpa_patterns = (
        r"(?:minimum|min\\.?|at least)\\s*(?:of\\s*)?(\\d{1,2}(?:\\.\\d{1,2})?)\\s*(?:%?\\s*)?(?:CGPA|GPA)",
        r"(?:CGPA|GPA)\\s*(?:of|>=|>|:)?\\s*(\\d{1,2}(?:\\.\\d{1,2})?)\\s*(?:or above|and above|minimum)?",
        r"(?:not less than|no less than)\\s*(\\d{1,2}(?:\\.\\d{1,2})?)\\s*(?:CGPA|GPA)",
    )
    minimum_cgpa = None
    for pattern in cgpa_patterns:
        match = re.search(pattern, clean, re.I)
        if match:
            candidate = float(match.group(1))
            if 0 <= candidate <= 10:
                minimum_cgpa = candidate
                break

    exclusions = [
        s.strip() for s in sentences
        if re.search(r"\\b(?:not eligible|excluding|except|not open to|ineligible|not applicable to)\\b", s, re.I)
    ]

    documents: list[tuple[str, str]] = []
    lowered_text = clean.lower()
    for term, display_name in DOCUMENT_TERMS.items():
        if re.search(rf"\\b{re.escape(term)}\\b", lowered_text):
            documents.append((display_name, _sentence_for_term(sentences, term)))

    actions = []
    for sentence in sentences:
        lowered = sentence.lower()
        if any(re.search(rf"\\b{word}\\b", lowered) for word in ACTION_WORDS):
            actions.append((sentence.strip(), sentence.strip()))

    dates = _extract_dates(sentences)
    warnings = []
    if not branches:
        warnings.append("No explicit branch restriction was identified; confirm whether this circular is open to all branches.")
    if not any(item.kind == "submission_deadline" for item in dates) and any(item.kind != "issue_date" for item in dates):
        warnings.append("Dates were found, but no clear submission deadline was identified. Verify their meaning before publishing.")
    if not documents and re.search(r"\\b(required documents|documents required|required items|bring the following)\\b", clean, re.I):
        warnings.append("A required-items section was found, but no recognized document names were extracted. Review the source text manually.")

    return StructuredExtraction(
        title, branches, semesters, minimum_cgpa, _unique_strings(exclusions),
        _unique_pairs(documents), _unique_pairs(actions), dates, warnings, text,
    )


def _sentences(text: str) -> list[str]:
    try:
        import spacy
        nlp = spacy.blank("en")
        nlp.add_pipe("sentencizer")
        return [s.text for s in nlp(text).sents if s.text.strip()]
    except Exception:
        return [s for s in re.split(r"(?<=[.!?])\\s+|\\n+", text) if s.strip()]


def _sentence_for_term(sentences: list[str], term: str) -> str:
    return next((s.strip() for s in sentences if term in s.lower()), term.title())


def _extract_dates(sentences: list[str]) -> list[CandidateDate]:
    result = []
    for sentence in sentences:
        for token in DATE_PATTERN.findall(sentence):
            parsed = _parse_date(token)
            lowered = sentence.lower()
            if re.search(r"\\b(?:last date|deadline|due date|on or before|before the|submit.*?\\bby\\b|submission.*?\\bby\\b|apply.*?\\bby\\b|register.*?\\bby\\b)\\b", lowered):
                kind, confidence = "submission_deadline", "high"
            elif re.search(r"\\b(?:will be held|held on|event date|event will take place|scheduled for|scheduled on|presentation will be)\\b", lowered):
                kind, confidence = "event_date", "high"
            elif re.search(r"\\b(?:date:|dated|issued on|circular date|notice date)\\b", lowered):
                kind, confidence = "issue_date", "high"
            else:
                kind, confidence = "uncertain", "low"
            result.append(CandidateDate(parsed, kind, sentence.strip(), confidence))
    # Keep only one entry per parsed date + classification.
    unique = {}
    for item in result:
        unique[(item.value, item.kind, item.source_text)] = item
    return list(unique.values())


def _parse_date(value: str) -> date | None:
    value = value.replace(",", "")
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _unique_strings(items: list[str]) -> list[str]:
    seen = set()
    return [item for item in items if not (item.lower() in seen or seen.add(item.lower()))]


def _unique_pairs(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    seen = set()
    return [item for item in items if not (item[0].lower() in seen or seen.add(item[0].lower()))]
