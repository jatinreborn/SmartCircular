"""Rule-based extraction of candidate circular facts for administrator verification."""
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
DOCUMENT_TERMS = {
    "project report": "Project report",
    "presentation slides": "Presentation slides",
    "working demonstration": "Working demonstration",
    "working demo": "Working demonstration",
    "project demonstration": "Project demonstration",
    "demo of the project": "Project demonstration",
    "marks card": "Marks card",
    "mark sheet": "Mark sheet",
    "marksheet": "Mark sheet",
    "income certificate": "Income certificate",
    "caste certificate": "Caste certificate",
    "aadhaar": "Aadhaar card",
    "aadhar": "Aadhaar card",
    "passport size photograph": "Passport-size photograph",
    "photograph": "Photograph",
    "photo": "Photograph",
    "bonafide certificate": "Bonafide certificate",
    "bonafide": "Bonafide certificate",
    "bank passbook": "Bank passbook",
    "resume": "Resume",
    "college id": "College ID card",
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
    units = _text_units(text)
    title = next((unit.strip()[:255] for unit in units if len(unit.strip()) > 8), None)

    branches = [
        branch for branch, aliases in BRANCH_ALIASES.items()
        if any(re.search(rf"\\b{re.escape(alias)}\\b", clean, re.I) for alias in aliases)
    ]

    semesters = sorted({int(value) for value in re.findall(
        r"\\b(?:semester|sem)\\s*(\\d)\\b", clean, re.I
    )})
    for start, end in re.findall(
        r"\\b(?:semester|sem)\\s*(\\d)\\s*(?:to|-|–)\\s*(\\d)\\b", clean, re.I
    ):
        semesters = sorted(set(semesters).union(range(int(start), int(end) + 1)))

    minimum_cgpa = _extract_minimum_cgpa(clean)
    exclusions = _unique_strings([
        unit.strip() for unit in units
        if re.search(
            r"\\b(?:not eligible|excluding|except|other than|not open to|ineligible|not applicable to|shall not apply)\\b",
            unit, re.I,
        )
    ])

    documents = []
    lowered = clean.lower()
    for term, display_name in DOCUMENT_TERMS.items():
        if re.search(rf"\\b{re.escape(term)}\\b", lowered):
            source = next((unit.strip() for unit in units if re.search(
                rf"\\b{re.escape(term)}\\b", unit, re.I
            )), term)
            documents.append((display_name, source))

    actions = []
    for unit in units:
        if re.search(r"\\b(?:" + "|".join(ACTION_WORDS) + r")\\b", unit, re.I):
            actions.append((unit.strip(), unit.strip()))

    dates = _extract_dates(units)
    warnings = []
    if not branches:
        warnings.append("No explicit branch restriction was identified; confirm whether this circular is open to all branches.")
    if not documents and re.search(
        r"\\b(?:required documents|documents required|required items|bring the following|must bring)\\b",
        clean, re.I,
    ):
        warnings.append("A required-items section was found, but no recognized items were extracted. Review the source text manually.")

    return StructuredExtraction(
        title=title,
        branches=branches,
        semesters=semesters,
        minimum_cgpa=minimum_cgpa,
        exclusions=exclusions,
        documents=_unique_pairs(documents),
        actions=_unique_pairs(actions),
        dates=dates,
        warnings=warnings,
        source_text=text,
    )


def _extract_minimum_cgpa(text: str) -> float | None:
    patterns = (
        r"\\b(?:minimum|min\\.?|at least)\\s*(?:of\\s*)?(\\d{1,2}(?:\\.\\d{1,2})?)\\s*(?:%\\s*)?(?:CGPA|GPA)\\b",
        r"\\b(?:CGPA|GPA)\\s*(?:of|:|>=|>)?\\s*(\\d{1,2}(?:\\.\\d{1,2})?)\\s*(?:or above|and above|minimum|or more)?\\b",
        r"\\b(?:not less than|no less than)\\s*(\\d{1,2}(?:\\.\\d{1,2})?)\\s*(?:CGPA|GPA)\\b",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            value = float(match.group(1))
            if 0 <= value <= 10:
                return value
    return None


def _text_units(text: str) -> list[str]:
    """Split on source line breaks first so separate dates do not share labels.

    Then split long lines into sentences. This avoids treating an entire OCR/PDF
    page as one spaCy sentence and assigning one date's context to every date.
    """
    units = []
    for line in text.replace("\\r", "\\n").split("\\n"):
        line = re.sub(r"\\s+", " ", line).strip()
        if not line:
            continue
        parts = re.split(r"(?<=[.!?])\\s+(?=[A-Z0-9])", line)
        units.extend(part.strip() for part in parts if part.strip())
    return units


def _extract_dates(units: list[str]) -> list[CandidateDate]:
    result = []
    for unit in units:
        for match in DATE_PATTERN.finditer(unit):
            token = match.group(0)
            parsed = _parse_date(token)
            # Classify each date only from the line/sentence containing that date.
            # The issue-date rule is checked before generic event wording.
            context = unit.lower()
            if re.search(r"\\b(?:circular date|notice date|issued on|date\\s*:|dated)\\b", context):
                kind, confidence = "issue_date", "high"
            elif re.search(
                r"\\b(?:last date|submission deadline|deadline|due date|on or before|"
                r"submit.{0,100}\\bby\\b|submission.{0,100}\\bby\\b|"
                r"apply.{0,100}\\bby\\b|register.{0,100}\\bby\\b)\\b",
                context,
            ):
                kind, confidence = "submission_deadline", "high"
            elif re.search(
                r"\\b(?:event date|will be held|held on|take place|scheduled for|"
                r"scheduled on|presentation will be|event will be)\\b",
                context,
            ):
                kind, confidence = "event_date", "high"
            else:
                kind, confidence = "uncertain", "low"
            result.append(CandidateDate(parsed, kind, unit.strip(), confidence))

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
