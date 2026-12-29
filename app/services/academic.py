"""Conservative academic parsing. Only supported rules may produce suggestions."""
import re

BRANCHES = {
    "AIML": r"AI\s*(?:(?:&|and)\s*|/\s*)?ML|artificial intelligence (?:and|&) machine learning",
    "AIDS": r"AI\s*(?:(?:&|and)\s*|/\s*)?DS|artificial intelligence (?:and|&) data science",
    "CSE": r"C\.?S\.?E|computer science(?: (?:and|&) engineering)?",
    "ECE": r"E\.?C\.?E|electronics (?:and|&) communication(?: engineering)?",
    "ISE": r"I\.?S\.?E|information science(?: (?:and|&) engineering)?",
    "EEE": r"EEE|electrical (?:and|&) electronics(?: engineering)?",
    "MECH": r"mech(?:anical)?(?: engineering)?",
    "CIVIL": r"civil(?: engineering)?",
}
ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII")
ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth")
NUMBER = rf"(?:\d{{1,2}}(?:\s*(?:st|nd|rd|th)\b)?|VIII|VII|VI|IV|V|III|II|I|{'|'.join(ORDINALS)})"
SEP = r"(?:,\s*(?:(?:and|or)\s+)?|(?:and|or|to|through)\s+|[&/–—-]\s*)"
SERIES = rf"{NUMBER}\b(?:\s*{SEP}{NUMBER}\b){{0,7}}"
SEM = r"sem(?:\s*ester)?(?:s|\(s\))?\.?"
SEMESTERS = re.compile(
    rf"\b{SEM}\s*(?:(?:no|nos|are|is)\.?\s*)?[:–—-]?\s*({SERIES})"
    rf"|\b({SERIES})[\s–—-]+{SEM}(?!\w)", re.I)
SEM_WARNING = "Unrecognized semester condition."


def _semester_context(clause):
    # OCR can separate letters within a numeral or the suffix of an ordinal.
    clause = re.sub(r"\b[IV](?:\s+[IV]){1,3}\b",
                    lambda m: m.group().replace(" ", ""), clause)
    clause = re.sub(r"\b([IV]{1,4})\s*(?:st|nd|rd|th)\b", r"\1", clause)
    clause = re.sub(r"\bsem(?:ester)?\s+nos?\.\s*", "semester ", clause, flags=re.I)
    # Document references describe evidence, not the applicant's current semester.
    clause = re.sub(
        rf"\b(?:{SERIES}\s+)?{SEM}[\s-]+(?:marks?[\s-]*(?:cards?|sheets?)|transcripts?|grade\s*cards?|results?)\b",
        "academic document", clause, flags=re.I)
    clause = re.sub(r"\b(?:all|any)\s+semesters?\b", "all levels", clause, flags=re.I)
    return re.sub(r"\bsem\.\s+(?=\d|[iv]+\b)", "sem ", clause, flags=re.I)


EXCLUDE = re.compile(r"\b(?:except|excluding|other than|not open to|not applicable to)\b", re.I)
NEGATIVE = re.compile(r"\b(?:not eligible|ineligible|shall not apply)\b", re.I)

LOW = r"minimum|min\.?|at least|(?:no|not) less than|>=|≥"
HIGH = r"maximum|max\.?|at most|not exceeding|(?:no|not) more than|<=|≤"
GT = r">|above|greater than|more than"
LT = r"<|below|less than"
OP = rf"(?:{LOW}|{HIGH}|{GT}|{LT})"
VALUE = r"[+-]?\d+(?:\.\d+)?"
CGPA = re.compile(
    rf"(?:(?P<before>{OP})\s*(?:of\s+)?(?:(?P<leading>{VALUE})\s*)?)?"
    rf"\b(?:cgpa|gpa)\b\s*(?:(?:is|of|should be|must be)\s+)?[:=]?\s*"
    rf"(?:(?:between\s+(?P<start>{VALUE})\s+and\s+(?P<end>{VALUE}))|"
    rf"(?P<after>{OP})?\s*(?:of\s+)?(?P<value>{VALUE})"
    rf"(?:\s*(?P<suffix>(?:or|and) (?:above|below|more|less)|minimum|maximum))?)?", re.I,
)


def valid_range(low, high, strict_low, strict_high):
    if any(x is not None and not 0 <= x <= 10 for x in (low, high)):
        return False
    lower, upper = low if low is not None else 0, high if high is not None else 10
    return lower < upper or (lower == upper and not (strict_low or strict_high))


def _grades(text, result, warn):
    # A second comparator often omits the repeated subject.
    text = re.sub(rf"(\bcgpa\s*{OP}\s*{VALUE})\s+(?:and|&)\s+(?={OP})",
                  r"\1 and CGPA ", text, flags=re.I)
    if re.search(r"\d\s*[<>≤≥]=?\s*(?:cgpa|gpa)\b", text, re.I):
        warn("Reversed CGPA comparison. Check both bounds manually.")
        return
    bounds = {}
    for match in CGPA.finditer(text):
        values = match.groupdict()
        tail = text[match.end():].lstrip()
        value = values["leading"] or values["value"]
        if (re.match(r"%|percent\b|marks\b|backlogs?\b|[-–]\s*\d|\.\d", tail, re.I)
                or (values["leading"] and values["value"])):
            warn("Check the CGPA expression and units manually.")
            continue
        if values["start"]:
            pairs = [("minimum", values["start"], False), ("maximum", values["end"], False)]
        elif value:
            op = values["before"] or values["after"] or values["suffix"] or ""
            if (values["before"] and values["after"]) or not op:
                warn("CGPA comparison missing or conflicting.")
                continue
            high = re.fullmatch(rf"{HIGH}|{LT}|(?:or|and) (?:below|less)", op, re.I)
            strict = bool(re.fullmatch(rf"{GT}|{LT}", op, re.I))
            pairs = [("maximum" if high else "minimum", value, strict)]
        else:
            warn("CGPA expression needs manual interpretation.")
            continue
        for side, number, strict in pairs:
            score = float(number)
            if not 0 <= score <= 10 or (side in bounds and bounds[side] != (score, strict)):
                warn("Invalid or conflicting CGPA limits.")
                continue
            bounds[side] = (score, strict)
    low, gt = bounds.get("minimum", (None, False))
    high, lt = bounds.get("maximum", (None, False))
    if not valid_range(low, high, gt, lt):
        warn("Contradictory CGPA range.")
        return
    result.minimum_cgpa, result.maximum_cgpa = low, high
    result.minimum_exclusive, result.maximum_exclusive = gt, lt


def _semesters(series, warn):
    values = []
    previous = 0
    for match in re.finditer(rf"\b{NUMBER}\b", series, re.I):
        token = match.group().upper()
        if token.lower() in ORDINALS:
            number = ORDINALS.index(token.lower()) + 1
        else:
            number = ROMAN.index(token) + 1 if token in ROMAN else int(re.match(r"\d+", token).group())
        if not 1 <= number <= 8:
            warn("Semester outside the supported 1–8 range.")
            return []
        if values and re.search(r"to|through|[-–—]", series[previous:match.start()], re.I):
            if number < values[-1]:
                warn("Descending semester range.")
                return []
            values.extend(range(values[-1]+1, number+1))
        else:
            values.append(number)
        previous = match.end()
    return values


def academic_rules(text, result):
    def warn(reason):
        if reason not in result.exclusions:
            result.exclusions.append(reason)
            result.warnings.append(reason)

    _grades(text, result, warn)
    for clause in re.split(r"(?<=[.!?;])\s+", _semester_context(text)):
        if re.search(r"\b(?:backlogs?|(?:first|second|third|fourth|final)[- ]year|arrears?|"
                     r"attendance|marks(?!\s+card)|percentage|section [A-Z])\b", clause, re.I):
            warn("Additional academic condition requires manual selection.")
        exclusion = EXCLUDE.search(clause)
        negative = NEGATIVE.search(clause)

        def excluded(start):
            return (exclusion and start > exclusion.start()) or (negative and start < negative.start())

        exclusion_found = False
        for code, pattern in BRANCHES.items():
            for match in re.finditer(rf"\b(?:{pattern})\b", clause, re.I):
                if excluded(match.start()):
                    exclusion_found = True
                    target = result.excluded_branches
                else:
                    target = result.branches
                if code not in target:
                    target.append(code)
        for match in SEMESTERS.finditer(clause):
            series = match.group(1) or match.group(2)
            if excluded(match.start()):
                exclusion_found = True
                target = result.excluded_semesters
            else:
                target = result.semesters
            target.extend(_semesters(series, warn))
        if (negative or exclusion) and not exclusion_found:
            warn("Unresolved exclusion. Check the source before choosing recipients.")
        if re.search(rf"\b{SEM}\b", SEMESTERS.sub(" ", clause), re.I):
            warn(SEM_WARNING)
        if re.search(r"\b(?:only|eligible|branches|branch|department|except|excluding)\b", clause, re.I):
            for code in re.findall(r"\b[A-Z]{2,6}\b", clause):
                if code not in {*BRANCHES, "AI", "ML", "DS", "GPA", "CGPA", "SEM", "SEMS", "ALL", "ONLY", "AND", "OR", "TO", "OF", "FOR", "THE", "FROM", "EXCEPT", *ROMAN}:
                    warn("Check unrecognized department or condition: " + code)
    result.semesters = sorted(set(result.semesters))
    result.excluded_semesters = sorted(set(result.excluded_semesters))
    if (result.excluded_branches or result.excluded_semesters) and re.search(
            r"\b(?:except|excluding|other than)\s+(?:[a-z]+\s+)?(?:students\s+)?with\b", text, re.I):
        warn("Complex exclusion requires manual selection.")
    if (set(result.branches) & set(result.excluded_branches)
            or set(result.semesters) & set(result.excluded_semesters)):
        warn("Conflicting inclusions and exclusions.")
    if result.exclusions:
        result.eligibility_state = "unsupported"
    elif (result.branches or result.semesters or result.excluded_branches or result.excluded_semesters
          or result.minimum_cgpa is not None or result.maximum_cgpa is not None):
        result.eligibility_state = "restricted"
    elif re.search(r"\ball (?:the )?(?:branches|students|departments|semesters)\b", text, re.I):
        result.eligibility_state = "unrestricted"
    else:
        result.eligibility_state = "missing"
        result.warnings.append("No reliable eligibility rule found. Confirm the intended audience.")
