from app.extensions import db
from app.models import CircularEligibility, StudentProfile, User
from app.services.information_extractor import extract_candidates
from app.services.matching import suggest_recipients


def test_deadline_is_not_confused_with_event_date():
    result = extract_candidates("Submit your form by 15 March 2027. The workshop is held on 20 March 2027.")
    assert {item.kind for item in result.dates} >= {"submission_deadline", "event_date"}


def test_matching_checks_branch_semester_and_cgpa(app):
    with app.app_context():
        user = User(email="student@test.local", role="student"); user.set_password("secret")
        db.session.add(user); db.session.flush()
        student = StudentProfile(user_id=user.id, full_name="Student", usn="TEST001", branch="CSE", semester=5, academic_year="2026", cgpa=7.5)
        db.session.add(student); db.session.commit()
        match = suggest_recipients(CircularEligibility(branches_csv="CSE", semesters_csv="5", minimum_cgpa=8.0), [student])[0]
        assert not match.eligible and "below" in match.reason


def test_matching_enforces_maximum_cgpa(app):
    with app.app_context():
        user = User(email="max-student@test.local", role="student"); user.set_password("secret")
        db.session.add(user); db.session.flush()
        student = StudentProfile(user_id=user.id, full_name="Student", usn="MAX001", branch="CSE", semester=5, academic_year="2026", cgpa=9.2)
        db.session.add(student); db.session.commit()
        criteria = CircularEligibility(branches_csv="CSE", semesters_csv="5", maximum_cgpa=8.5)
        match = suggest_recipients(criteria, [student])[0]
        assert not match.eligible
        assert "exceeds the maximum" in match.reason
