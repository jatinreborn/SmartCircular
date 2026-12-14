"""Idempotently create 200 fictional student profiles and demo circulars."""
from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from app.extensions import db
from app.models import (Circular, CircularAction, CircularDeadline, CircularEligibility,
                        CircularRecipient, StudentProfile, StudentTask, User)

BRANCHES = ("CSE", "AIDS", "AIML", "ECE", "MECH")
BRANCH_CODES = {"CSE": "CS", "AIDS": "AD", "AIML": "ML", "ECE": "EC", "MECH": "ME"}
FIRST_NAMES = (
    "Aarav", "Aadhya", "Aditya", "Ananya", "Arjun", "Asha", "Avinash", "Bhavana",
    "Charan", "Deepa", "Dhruv", "Diya", "Gagan", "Harini", "Ishaan", "Ishita",
    "Karthik", "Kavya", "Krishna", "Lakshmi", "Madhav", "Meera", "Nikhil", "Nisha",
    "Pranav", "Pooja", "Rahul", "Riya", "Rohan", "Sahana", "Sanjay", "Shreya",
    "Tanvi", "Tejas", "Varun", "Vidya", "Yash", "Zoya", "Anirudh", "Keerthi",
)
LAST_NAMES = ("Rao", "Shetty", "Naik", "Bhat", "Pai")
SECTIONS = ("A", "B", "C", "D")


def build_student_records():
    """Return exactly 200 deterministic, fictional profiles across five branches."""
    records = []
    for index in range(1, 201):
        branch = BRANCHES[(index - 1) % len(BRANCHES)]
        first_name = FIRST_NAMES[(index - 1) % len(FIRST_NAMES)]
        last_name = LAST_NAMES[(index - 1) // len(FIRST_NAMES)]
        semester = ((index - 1) // len(BRANCHES)) % 8 + 1
        cgpa = round(6.0 + ((index * 17) % 41) / 10, 2)
        records.append({
            "index": index,
            "name": f"{first_name} {last_name}",
            "usn": f"4SM26{BRANCH_CODES[branch]}{index:03d}",
            "email": f"student{index:03d}@smartcircular.demo",
            "branch": branch,
            "semester": semester,
            "section": SECTIONS[(index - 1) % len(SECTIONS)],
            "academic_year": "2026-27" if semester <= 6 else "2025-26",
            "cgpa": cgpa,
        })
    return records


def create_demo_data() -> None:
    app = create_app()
    with app.app_context():
        db.create_all()
        admin = User.query.filter_by(email="admin@smartcircular.demo").first()
        if not admin:
            admin = User(email="admin@smartcircular.demo", role="admin")
            admin.set_password("Admin@123")
            db.session.add(admin)
        db.session.flush()

        # Update earlier synthetic seed accounts in place, then add the remaining profiles.
        for record in build_student_records():
            email = record["email"]
            user = User.query.filter_by(email=email).first()
            if user is None:
                legacy_email = f"student{record['index']:02d}@smartcircular.demo"
                user = User.query.filter_by(email=legacy_email).first()
                if user is not None:
                    user.email = email
            if user is None:
                user = User(email=email, role="student")
                user.set_password("Student@123")
                db.session.add(user)
                db.session.flush()
            user.role = "student"
            profile = StudentProfile.query.filter_by(user_id=user.id).first()
            if profile is None:
                profile = StudentProfile(
                    user_id=user.id, full_name=record["name"], usn=record["usn"],
                    branch=record["branch"], semester=record["semester"],
                    section=record["section"], academic_year=record["academic_year"],
                    cgpa=record["cgpa"],
                )
                db.session.add(profile)
            else:
                profile.full_name = record["name"]
                profile.usn = record["usn"]
                profile.branch = record["branch"]
                profile.semester = record["semester"]
                profile.section = record["section"]
                profile.academic_year = record["academic_year"]
                profile.cgpa = record["cgpa"]
        db.session.flush()

        if not Circular.query.filter_by(title="CSE Semester 5 Innovation Grant").first():
            _create_published_example(admin)
        if not Circular.query.filter_by(title="Draft: Student Innovation Showcase").first():
            _create_draft_example(admin)
        db.session.commit()
        print(f"Demo data is ready: {StudentProfile.query.count()} student profiles.")
        print("Admin: admin@smartcircular.demo / Admin@123")
        print("Student: student001@smartcircular.demo / Student@123")


def _write_demo_file(name: str, body: str) -> str:
    app = create_app()
    path = Path(app.config["UPLOAD_FOLDER"])
    path.mkdir(parents=True, exist_ok=True)
    (path / name).write_text(body, encoding="utf-8")
    return name


def _create_published_example(admin: User) -> None:
    body = """CSE Semester 5 Innovation Grant
Eligible CSE semester 5 students with minimum 8.00 CGPA may apply.
Submit the application form, marks card, and bank passbook copy by 15 March 2027.
The project presentation takes place on 25 March 2027. Students who have already received this grant are not eligible."""
    circular = Circular(title="CSE Semester 5 Innovation Grant", original_filename="innovation-grant-demo.txt", stored_file_path=_write_demo_file("innovation-grant-demo.txt", body), source_type="plain_text", extracted_text=body, generated_summary="Eligible CSE semester 5 students can apply for the Innovation Grant after checking the stated CGPA and document requirements.", detailed_summary="Submit the required documents before the application deadline. The later presentation date is an event date, not an application deadline.", ai_mode="mock", processing_status="APPROVED", publication_status="PUBLISHED", uploaded_by_id=admin.id, published_by_id=admin.id, published_at=datetime.utcnow(), reviewed_at=datetime.utcnow())
    circular.eligibility = CircularEligibility(branches_csv="CSE", semesters_csv="5", minimum_cgpa=8.0, exclusions="Students who have already received this grant are not eligible.", verification_status="reviewed")
    deadline = CircularDeadline(circular=circular, deadline_type="submission_deadline", deadline_date=date(2027, 3, 15), description="Grant application submission", source_text="Submit ... by 15 March 2027.", confidence="high", verification_status="reviewed")
    event = CircularDeadline(circular=circular, deadline_type="event_date", deadline_date=date(2027, 3, 25), description="Project presentation", source_text="The project presentation takes place on 25 March 2027.", confidence="high", verification_status="reviewed")
    db.session.add_all([circular, deadline, event])
    db.session.flush()
    actions = [CircularAction(circular_id=circular.id, action_description="Submit the completed grant application form.", due_date=date(2027, 3, 15), sort_order=0), CircularAction(circular_id=circular.id, action_description="Attach a marks card and bank passbook copy.", due_date=date(2027, 3, 15), sort_order=1)]
    db.session.add_all(actions)
    db.session.flush()
    for student in StudentProfile.query.filter_by(branch="CSE", semester=5).all():
        if student.cgpa is not None and student.cgpa >= 8:
            db.session.add(CircularRecipient(circular_id=circular.id, student_id=student.id, matching_status="selected", match_reason="CSE semester 5 and CGPA meets 8.00 minimum."))
            for action in actions:
                db.session.add(StudentTask(student_id=student.id, circular_id=circular.id, action_id=action.id, task_description=action.action_description, due_date=action.due_date))


def _create_draft_example(admin: User) -> None:
    body = """Student Innovation Showcase
All branches may register for the event. Registration closes on 20 April 2027. Submit a one-page project abstract."""
    circular = Circular(title="Draft: Student Innovation Showcase", original_filename="showcase-draft.txt", stored_file_path=_write_demo_file("showcase-draft.txt", body), source_type="plain_text", extracted_text=body, generated_summary="DEMO / MOCK AI OUTPUT — all branches may register for the innovation showcase.", detailed_summary="This draft has not been published and is therefore invisible to students.", ai_mode="mock", processing_status="ANALYZED", publication_status="PENDING_REVIEW", uploaded_by_id=admin.id)
    circular.eligibility = CircularEligibility(verification_status="needs_review")
    db.session.add(circular)


if __name__ == "__main__":
    create_demo_data()
