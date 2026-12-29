"""Rule-based extraction of candidate circular facts for administrator verification."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

from .academic import academic_rules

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
ACTION_WORDS = ("submit", "apply", "register", "upload", "fill", "complete", "attend", "bring", "report", "pay", "carry")
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DAY = r"\d{1,2}(?:\s*(?:st|nd|rd|th))?"
YEAR = r"(?:\d{4}|\d{2})"
DATE_PATTERN = re.compile(
    rf"\b(?:\d{{4}}\s*-\s*\d{{1,2}}\s*-\s*\d{{1,2}}|"
    rf"\d{{1,2}}\s*([./-])\s*\d{{1,2}}\s*\1\s*{YEAR}|"
    rf"{DAY}\s+{MONTH}\.?[\s,]+{YEAR}|{MONTH}\.?\s+{DAY}[\s,]+{YEAR})\b", re.I,
)

# Scan left to right. Each label belongs to the next date, never to a whole paragraph.
DATE_LABEL = re.compile(
    r"\b(?:(?P<submission_deadline>last\s+date|due\s+date|deadline|on\s+or\s+before|"
    r"(?:registration|applications?|submissions?)\s+(?:close[sd]?|end[sd]?|are\s+invited\s+until)|"
    r"(?:submit|submission|apply|pay|upload|register|registration|applications?|payment)\b"
    r"[^.;:!?]{0,90}?\b(?:by|before|until|latest\s+by))|"
    r"(?P<exam_date>(?:exams?|examinations?|tests?|internal\s+assessment)\s+"
    r"(?:date|on|(?:is\s+|will\s+be\s+)?(?:scheduled|held|conducted)\s+(?:on|for)))|"
    r"(?P<event_date>(?:(?:document\s+)?verification|interviews?|presentations?|events?|"
    r"programmes?|workshops?|seminars?|meetings?)\s+(?:date|on)|"
    r"(?:held|conducted|scheduled)\s+(?:on|for)|will\s+be\s+held|take\s+place)|"
    r"(?P<issue_date>(?:circular|notice|notification|issue)\s+date|issued\s+on|dated))\b", re.I,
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
    maximum_cgpa: float | None = None
    minimum_exclusive: bool = False
    maximum_exclusive: bool = False
    excluded_branches: list[str] = field(default_factory=list)
    excluded_semesters: list[int] = field(default_factory=list)
    eligibility_state: str = "missing"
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

    documents = []
    lowered = clean.lower()
    for term, display_name in DOCUMENT_TERMS.items():
        if term == "photograph" and "passport size photograph" in lowered:
            continue
        if re.search(rf"\b{re.escape(term)}\b", lowered):
            source = next((unit.strip() for unit in units if re.search(
                rf"\b{re.escape(term)}\b", unit, re.I
            )), term)
            documents.append((display_name, source))

    actions = []
    for unit in units:
        instruction = re.sub(r"\b(?:last date to apply|project report|report card)\b", "", unit, flags=re.I)
        if re.search(r"\b(?:" + "|".join(ACTION_WORDS) + r")\b", instruction, re.I):
            actions.append((unit.strip(), unit.strip()))

    dates = _extract_dates(text)
    warnings = []
    if not documents and re.search(
        r"\b(?:required documents|documents required|required items|bring the following|must bring)\b",
        clean, re.I,
    ):
        warnings.append("A required-items section was found, but no recognized items were extracted. Review the source text manually.")

    result = StructuredExtraction(
        title=title,
        documents=_unique_pairs(documents),
        actions=_unique_pairs(actions),
        dates=dates,
        warnings=warnings,
        source_text=text,
    )
    academic_rules(clean, result)
    return result


def _text_units(text: str) -> list[str]:
    """Split on source line breaks first so separate dates do not share labels.

    Then split long lines into sentences. This avoids treating an entire OCR/PDF
    page as one spaCy sentence and assigning one date's context to every date.
    """
    units = []
    for line in text.replace("\r", "\n").split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            continue
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", line)
        units.extend(part.strip() for part in parts if part.strip())
    return units


def reference_header(prefix: str) -> bool:
    return bool(re.search(r"\bref(?:erence)?\.?\s*(?:no\.?)?\s*[:#-]?\s*[\w./-]+\s+date\s*[:–-]\s*$",
                          prefix, re.I))


def _extract_dates(text: str) -> list[CandidateDate]:
    results = []
    start = 0
    for match in DATE_PATTERN.finditer(text):
        token = match.group()
        day = _parse_date(token)
        prefix = text[max(start, match.start() - 220):match.start()]
        # Keep a label across a wrapped line, but never across a completed sentence.
        context = re.split(r"[;!?]|\.(?=\s)", prefix)[-1].strip()
        labels = list(DATE_LABEL.finditer(context))
        kind = "uncertain"
        if reference_header(prefix):
            kind = "issue_date"
        elif labels:
            kind = labels[-1].lastgroup
        elif re.fullmatch(r"date\s*[:\-]?", context, re.I) or re.search(r"\n\s*date\s*:", context, re.I):
            kind = "issue_date"
        elif results and re.fullmatch(r",?\s*(?:and|&|,)", context, re.I):
            kind = results[-1].kind
        if day is None:
            kind = "uncertain"
        evidence = text[match.start() - len(prefix):match.end()].strip()
        results.append(CandidateDate(day, kind, evidence, "low" if kind == "uncertain" else "high"))
        start = match.end()
    return results


def review_type(item):
    """Show a corrected proposal for previously unclassified reference headers."""
    if (item.deadline_type == "uncertain" and item.verification_status == "needs_review"
            and item.deadline_date and item.source_text):
        match = DATE_PATTERN.search(item.source_text)
        if (match and reference_header(item.source_text[:match.start()])
                and _parse_date(match.group()) == item.deadline_date):
            return "issue_date"
    return item.deadline_type


def _parse_date(value: str) -> date | None:
    value = re.sub(r"(?<=\d)\s*(?:st|nd|rd|th)\b", "", value, flags=re.I)
    value = re.sub(r"\bsept\b", "Sep", value, flags=re.I)
    value = re.sub(r"(?<=[a-zA-Z])\.", "", value)
    value = re.sub(r"\s*[./-]\s*", "-", value)
    value = " ".join(value.replace(",", " ").split())
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d-%m-%y", "%d %B %Y", "%d %b %Y",
                "%B %d %Y", "%b %d %Y", "%d %B %y", "%d %b %y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _unique_pairs(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    seen = set()
    return [item for item in items if not (item[0].lower() in seen or seen.add(item[0].lower()))]
