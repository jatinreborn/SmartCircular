"""Conservative regex/spaCy-assisted candidate extraction; all outputs require review."""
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
DOCUMENT_TERMS = ("marks card", "mark sheet", "income certificate", "caste certificate", "aadhaar", "aadhar", "photo", "bonafide", "bank passbook", "resume")
ACTION_WORDS = ("submit", "apply", "register", "upload", "fill", "complete", "attend")
DATE_PATTERN = re.compile(r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)[, ]+\d{2,4})\b", re.I)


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
    branches = [key for key, aliases in BRANCH_ALIASES.items() if any(re.search(rf"\b{re.escape(alias)}\b", clean, re.I) for alias in aliases)]
    semesters = sorted({int(v) for v in re.findall(r"\b(?:semester|sem)\s*(\d)\b", clean, re.I)})
    range_match = re.search(r"\b(?:semester|sem)\s*(\d)\s*(?:to|-|–)\s*(\d)\b", clean, re.I)
    if range_match:
        semesters = sorted(set(semesters).union(range(int(range_match.group(1)), int(range_match.group(2)) + 1)))
    cgpa_match = re.search(r"(?:minimum|min\.?|at least)\s*(?:of\s*)?(\d(?:\.\d{1,2})?)\s*(?:CGPA|cgpa)", clean, re.I)
    minimum_cgpa = float(cgpa_match.group(1)) if cgpa_match else None
    exclusions = [s for s in sentences if re.search(r"\b(?:not eligible|excluding|except|not open to|ineligible)\b", s, re.I)]
    documents = []
    actions = []
    for sentence in sentences:
        lowered = sentence.lower()
        for term in DOCUMENT_TERMS:
            if term in lowered:
                documents.append((term.title(), sentence.strip()))
        if any(re.search(rf"\b{word}\b", lowered) for word in ACTION_WORDS):
            actions.append((sentence.strip(), sentence.strip()))
    dates = _extract_dates(sentences)
    warnings = []
    if not branches:
        warnings.append("No explicit branch restriction was identified; confirm whether this circular is open to all branches.")
    if not any(item.kind == "submission_deadline" for item in dates) and dates:
        warnings.append("Dates were found, but none had clear deadline language. Verify their meaning before publishing.")
    return StructuredExtraction(title, branches, semesters, minimum_cgpa, exclusions, _unique_pairs(documents), _unique_pairs(actions), dates, warnings, text)


def _sentences(text: str) -> list[str]:
    try:
        import spacy
        nlp = spacy.blank("en")
        nlp.add_pipe("sentencizer")
        return [s.text for s in nlp(text).sents if s.text.strip()]
    except Exception:
        return [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def _extract_dates(sentences: list[str]) -> list[CandidateDate]:
    result = []
    for sentence in sentences:
        for token in DATE_PATTERN.findall(sentence):
            parsed = _parse_date(token)
            lowered = sentence.lower()
            if re.search(r"\b(last date|deadline|(?:submit|submission|apply|register).*?\b(?:by|before))\b", lowered):
                kind, confidence = "submission_deadline", "high"
            elif re.search(r"\b(event|workshop|held on|scheduled)\b", lowered):
                kind, confidence = "event_date", "medium"
            elif re.search(r"\b(date:|dated|issued)\b", lowered):
                kind, confidence = "issue_date", "medium"
            else:
                kind, confidence = "uncertain", "low"
            result.append(CandidateDate(parsed, kind, sentence.strip(), confidence))
    return result


def _parse_date(value: str) -> date | None:
    value = value.replace(",", "")
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _unique_pairs(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    seen = set()
    return [item for item in items if not (item[0].lower() in seen or seen.add(item[0].lower()))]
