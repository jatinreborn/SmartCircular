from __future__ import annotations

import json
from dataclasses import dataclass

from ..models import CircularEligibility, StudentProfile
from .academic import SEM_WARNING


# Versioned restrictions coexist with legacy free-text exclusions in the existing Text column.
PREFIX = "rules-v1:"


def rules_for(criteria):
    raw = criteria.exclusions if criteria else None
    if raw and raw.startswith(PREFIX):
        rules = json.loads(raw[len(PREFIX):])
        # Older extractions cached a blocking warning even for marks-card references.
        # Recover only when the source now parses cleanly with the same saved limits.
        if (rules.get("warnings") == [SEM_WARNING] and criteria.source_text
                and criteria.verification_status == "needs_review"):
            from .information_extractor import extract_candidates
            fresh = extract_candidates(criteria.source_text)
            if (fresh.eligibility_state == "restricted" and fresh.semesters
                    and ",".join(map(str, fresh.semesters)) == criteria.semesters_csv
                    and set(fresh.branches) == set(filter(None, (criteria.branches_csv or "").split(",")))
                    and (fresh.minimum_cgpa, fresh.maximum_cgpa) == (criteria.minimum_cgpa, criteria.maximum_cgpa)
                    and fresh.excluded_semesters == rules["excluded_semesters"]
                    and fresh.excluded_branches == rules["excluded_branches"]):
                rules.update(state="restricted", warnings=[])
        return rules
    # Legacy drafts have no explicit all-students flag. A blank rule is ambiguous.
    restricted = criteria and (criteria.branches_csv or criteria.semesters_csv
        or criteria.minimum_cgpa is not None or criteria.maximum_cgpa is not None)
    warnings = [raw] if raw else []
    if criteria and criteria.academic_years_csv:
        warnings.append("Check academic year restrictions manually.")
    state = "unsupported" if warnings else "restricted" if restricted else "missing"
    return dict(state=state, excluded_branches=[], excluded_semesters=[],
                minimum_exclusive=False, maximum_exclusive=False, warnings=warnings,
                legacy_text=raw or "")


def store_rules(criteria, rules):
    criteria.exclusions = PREFIX + json.dumps(rules, ensure_ascii=False, sort_keys=True)


def candidate_eligibility(result):
    criteria = CircularEligibility(branches_csv=",".join(result.branches),
        semesters_csv=",".join(map(str, result.semesters)), minimum_cgpa=result.minimum_cgpa,
        maximum_cgpa=result.maximum_cgpa, source_text=result.source_text)
    store_rules(criteria, dict(state=result.eligibility_state, warnings=result.exclusions,
        excluded_branches=result.excluded_branches, excluded_semesters=result.excluded_semesters,
        minimum_exclusive=result.minimum_exclusive, maximum_exclusive=result.maximum_exclusive))
    return criteria


def criteria_key(criteria):
    if not criteria:
        return None
    return (frozenset(s.strip().upper() for s in (criteria.branches_csv or "").split(",") if s.strip()),
            frozenset(s.strip() for s in (criteria.semesters_csv or "").split(",") if s.strip()),
            criteria.minimum_cgpa, criteria.maximum_cgpa, rules_for(criteria))


@dataclass
class MatchResult:
    student: StudentProfile
    eligible: bool
    reason: str


def suggest_recipients(eligibility: CircularEligibility | None, students: list[StudentProfile]) -> list[MatchResult]:
    """Transparent deterministic matching; missing data never satisfies explicit requirements."""
    if eligibility is None:
        return [MatchResult(student, False, "No reviewed eligibility criteria are available.") for student in students]
    branches = {item.strip().upper() for item in (eligibility.branches_csv or "").split(",") if item.strip()}
    semesters = {int(item) for item in (eligibility.semesters_csv or "").split(",") if item.strip().isdigit()}
    rules = rules_for(eligibility)
    if rules["state"] in {"unsupported", "missing"}:
        return [MatchResult(s, False, "Manual review required. Eligibility is " + rules["state"] + ".") for s in students]
    results = []
    for student in students:
        reasons = []
        if student.branch.upper() in rules["excluded_branches"] or student.semester in rules["excluded_semesters"]:
            results.append(MatchResult(student, False, "Branch or semester explicitly excluded."))
            continue
        if branches and student.branch.upper() not in branches:
            results.append(MatchResult(student, False, f"Branch {student.branch} is not in the stated eligible branches."))
            continue
        if semesters and student.semester not in semesters:
            results.append(MatchResult(student, False, f"Semester {student.semester} is not in the stated eligible semesters."))
            continue
        if eligibility.minimum_cgpa is not None:
            if student.cgpa is None:
                results.append(MatchResult(student, False, "CGPA is missing for an explicit CGPA requirement."))
                continue
            if rules["minimum_exclusive"] and student.cgpa <= eligibility.minimum_cgpa:
                results.append(MatchResult(student, False, f"CGPA must be above {eligibility.minimum_cgpa:g}."))
                continue
            if student.cgpa < eligibility.minimum_cgpa:
                results.append(MatchResult(student, False, f"CGPA {student.cgpa:.2f} is below {eligibility.minimum_cgpa:.2f}."))
                continue
            reasons.append(f"CGPA {student.cgpa:.2f} {'>' if rules['minimum_exclusive'] else '>='} {eligibility.minimum_cgpa:g}")
        if eligibility.maximum_cgpa is not None:
            if student.cgpa is None:
                results.append(MatchResult(student, False, "CGPA is missing for an explicit CGPA requirement."))
                continue
            if rules["maximum_exclusive"] and student.cgpa >= eligibility.maximum_cgpa:
                results.append(MatchResult(student, False, f"CGPA must be below {eligibility.maximum_cgpa:g}."))
                continue
            if student.cgpa > eligibility.maximum_cgpa:
                results.append(MatchResult(student, False, f"CGPA {student.cgpa:.2f} exceeds the maximum of {eligibility.maximum_cgpa:.2f}."))
                continue
            reasons.append(f"CGPA {student.cgpa:.2f} {'<' if rules['maximum_exclusive'] else '<='} {eligibility.maximum_cgpa:g}")
        if rules["excluded_branches"] or rules["excluded_semesters"]:
            reasons.append("Outside the excluded branches and semesters")
        if branches:
            reasons.append(f"Branch {student.branch} matches")
        elif not rules["excluded_branches"]:
            reasons.append("All branches")
        if semesters:
            reasons.append(f"semester {student.semester} matches")
        results.append(MatchResult(student, True, "; ".join(reasons) + "."))
    return results
