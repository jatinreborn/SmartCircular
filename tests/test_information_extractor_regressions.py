from datetime import date

from app.services.information_extractor import extract_candidates


def test_extracts_project_presentation_requirements_and_actions():
    text = """
    Department of Computer Science and Engineering
    Eligibility: CSE students in Semester 5.
    Required items: Students must bring their project report, presentation slides,
    and working demonstration.
    Students must submit their presentation slides on or before 12 December 2026.
    The presentation will be held on 15 December 2026.
    """
    result = extract_candidates(text)

    assert "CSE" in result.branches
    assert 5 in result.semesters
    document_names = {name for name, _source in result.documents}
    assert {"Project report", "Presentation slides", "Working demonstration"} <= document_names
    assert any("submit" in action.lower() for action, _source in result.actions)


def test_circular_issue_date_is_not_misclassified_as_an_event():
    text = """
    Date: 08 December 2026
    Submission deadline: 12 December 2026.
    The presentation will be held on 15 December 2026.
    """
    result = extract_candidates(text)
    kinds_by_date = {item.value: item.kind for item in result.dates}

    assert kinds_by_date[date(2026, 12, 8)] == "issue_date"
    assert kinds_by_date[date(2026, 12, 12)] == "submission_deadline"
    assert kinds_by_date[date(2026, 12, 15)] == "event_date"


def test_extracts_common_minimum_cgpa_wordings():
    for text in ("Minimum CGPA of 7.0 is required.", "Students must have a CGPA of 7.5 or above."):
        result = extract_candidates(text)
        assert result.minimum_cgpa in {7.0, 7.5}
