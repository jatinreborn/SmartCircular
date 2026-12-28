from __future__ import annotations

from dataclasses import dataclass

from ..models import CircularEligibility, StudentProfile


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
    results = []
    for student in students:
        reasons = []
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
            if student.cgpa < eligibility.minimum_cgpa:
                results.append(MatchResult(student, False, f"CGPA {student.cgpa:.2f} is below {eligibility.minimum_cgpa:.2f}."))
                continue
            reasons.append(f"CGPA {student.cgpa:.2f} meets the minimum of {eligibility.minimum_cgpa:.2f}")
        if eligibility.maximum_cgpa is not None:
            if student.cgpa is None:
                results.append(MatchResult(student, False, "CGPA is missing for an explicit CGPA requirement."))
                continue
            if student.cgpa > eligibility.maximum_cgpa:
                results.append(MatchResult(student, False, f"CGPA {student.cgpa:.2f} exceeds the maximum of {eligibility.maximum_cgpa:.2f}."))
                continue
            reasons.append(f"CGPA {student.cgpa:.2f} is within the maximum of {eligibility.maximum_cgpa:.2f}")
        reasons.append("All branches" if not branches else f"Branch {student.branch} matches")
        if semesters:
            reasons.append(f"semester {student.semester} matches")
        results.append(MatchResult(student, True, "; ".join(reasons) + "."))
    return results
