"""Idempotently create 200 fictional student profiles and demo circulars."""
from __future__ import annotations

import os
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from app.extensions import db
from app.models import (Circular, CircularAction, CircularDeadline, CircularDocumentRequirement, CircularEligibility,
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


def _demo_passwords(deployment):
    defaults = {"admin": "Admin@123", "student": "Student@123"}
    passwords = {}
    for role, fallback in defaults.items():
        key = f"DEMO_{role.upper()}_PASSWORD"
        value = os.environ.get(key, "" if deployment else fallback)
        if not value.strip() or (deployment and value in defaults.values()):
            raise SystemExit(f"Configure a non-empty, non-default {key} before deployment.")
        passwords[role] = value
    return passwords


def _shared_hash(accounts, password):
    # Each demo role shares one credential. Verify once and converge legacy hashes
    # in the seed transaction before the public server starts.
    accounts = list(accounts)
    hashes = Counter(account.password_hash for account in accounts)
    common = hashes.most_common(1)[0][0] if hashes else None
    representative = User(password_hash=common)
    if not representative.password_hash or not representative.check_password(password):
        representative.set_password(password)
    return representative.password_hash


def create_demo_data(*, deployment=False) -> None:
    app = create_app()
    with app.app_context():
        db.create_all()
        passwords = _demo_passwords(deployment)
        users = {user.email: user for user in User.query.all()}
        profiles = {profile.user_id: profile for profile in StudentProfile.query.all()}
        admin = users.get("admin@smartcircular.demo")
        if not admin:
            admin = User(email="admin@smartcircular.demo", role="admin")
            db.session.add(admin)
        if deployment or not admin.password_hash:
            admin.password_hash = _shared_hash([admin], passwords["admin"])
        student_hash = None
        if deployment:
            student_hash = _shared_hash((u for u in users.values() if u.role == "student"), passwords["student"])
            # Preserve the deployment's previous role-wide credential policy.
            for account in users.values():
                if account.role == "admin":
                    account.password_hash = admin.password_hash
                elif account.role == "student":
                    account.password_hash = student_hash
        db.session.flush()

        # Update earlier synthetic seed accounts in place, then add the remaining profiles.
        for record in build_student_records():
            email = record["email"]
            user = users.get(email)
            if user is None:
                legacy_email = f"student{record['index']:02d}@smartcircular.demo"
                user = users.get(legacy_email)
                if user is not None:
                    user.email = email
            if user is None:
                user = User(email=email, role="student")
                db.session.add(user)
            user.role = "student"
            if deployment or not user.password_hash:
                if student_hash is None:
                    student_hash = _shared_hash([], passwords["student"])
                user.password_hash = student_hash
            profile = profiles.get(user.id)
            if profile is None:
                profile = StudentProfile(
                    user=user, full_name=record["name"], usn=record["usn"],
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

        # Keep the primary demo login eligible for the full student-facing walkthrough.
        demo_student = User.query.filter_by(email="student001@smartcircular.demo").first()
        if demo_student and demo_student.student_profile:
            demo_student.student_profile.branch = "CSE"
            demo_student.student_profile.semester = 5
            demo_student.student_profile.cgpa = 8.6
            demo_student.student_profile.academic_year = "2026-27"

        if not Circular.query.filter_by(title="CSE Semester 5 Innovation Grant").first():
            _create_published_example(admin)
        _ensure_innovation_grant_documents()
        _create_additional_published_examples(admin)
        if not Circular.query.filter_by(title="Draft: Student Innovation Showcase").first():
            _create_draft_example(admin)
        db.session.commit()
        print(f"Demo data is ready: {StudentProfile.query.count()} student profiles.")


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



def _ensure_innovation_grant_documents() -> None:
    circular = Circular.query.filter_by(title="CSE Semester 5 Innovation Grant").first()
    if not circular:
        return
    existing = {item.document_name.casefold() for item in circular.document_requirements}
    for name in ("Completed grant application form", "Latest semester marks card", "Bank passbook copy"):
        if name.casefold() not in existing:
            db.session.add(CircularDocumentRequirement(
                circular_id=circular.id, document_name=name,
                description="Required for the grant application.", verification_status="reviewed",
            ))


def _create_additional_published_examples(admin: User) -> None:
    examples = [
        {
            "title": "Student Project Expo 2027",
            "filename": "project-expo-2027-demo.txt",
            "body": "Student Project Expo 2027\nSemester 5 students from all branches may register individually or in teams of up to four. Submit a one-page project abstract by 10 February 2027. Bring the working prototype and project report for the exhibition on 20 February 2027.",
            "summary": "Semester 5 students across all branches can register a project for the college expo. Submit a one-page abstract before the registration deadline.",
            "detail": "Register your project by submitting a one-page abstract. Teams may include up to four students. Shortlisted teams must bring a working prototype and project report for the exhibition.",
            "branches": None, "semesters": "5", "cgpa": None,
            "deadline": date(2027, 2, 10), "event": date(2027, 2, 20),
            "documents": ["One-page project abstract", "Project report"],
            "actions": ["Submit the one-page project abstract.", "Prepare the project report and working prototype."],
        },
        {
            "title": "CSE Technical Symposium — Paper Submissions",
            "filename": "cse-symposium-demo.txt",
            "body": "CSE Technical Symposium — Paper Submissions\nCSE Semester 5 students may submit an original technical paper individually or in a team of up to three. Submit the paper in PDF format and a short author declaration by 5 February 2027. Selected papers will be presented on 18 February 2027.",
            "summary": "CSE semester 5 students can submit an original technical paper for the department symposium. A PDF paper and author declaration are required.",
            "detail": "Submit an original technical paper as a PDF along with a short author declaration. Teams may contain up to three authors. Selected papers will be invited for presentation at the department symposium.",
            "branches": "CSE", "semesters": "5", "cgpa": None,
            "deadline": date(2027, 2, 5), "event": date(2027, 2, 18),
            "documents": ["Technical paper (PDF)", "Author declaration"],
            "actions": ["Upload the technical paper in PDF format.", "Submit the signed author declaration."],
        },
        {
            "title": "Industry Readiness Workshop Registration",
            "filename": "industry-readiness-workshop-demo.txt",
            "body": "Industry Readiness Workshop Registration\nStudents in Semester 5 and Semester 6 from all branches may register for the industry readiness workshop. Submit a current resume and college ID details by 28 January 2027. The workshop will be held on 3 February 2027.",
            "summary": "Semester 5 and 6 students from all branches can register for an industry readiness workshop. A current resume and college ID details are required.",
            "detail": "Complete registration by submitting your current resume and college ID details. The workshop covers interview preparation, professional communication and placement readiness.",
            "branches": None, "semesters": "5,6", "cgpa": None,
            "deadline": date(2027, 1, 28), "event": date(2027, 2, 3),
            "documents": ["Updated resume (PDF)", "College ID card details"],
            "actions": ["Submit your updated resume.", "Complete the workshop registration form."],
        },
    ]
    for item in examples:
        if Circular.query.filter_by(title=item["title"]).first():
            continue
        body = item["body"]
        circular = Circular(
            title=item["title"], original_filename=item["filename"],
            stored_file_path=_write_demo_file(item["filename"], body),
            source_type="plain_text", extracted_text=body,
            generated_summary=item["summary"], detailed_summary=item["detail"],
            ai_mode="seeded-demo", processing_status="APPROVED",
            publication_status="PUBLISHED", uploaded_by_id=admin.id,
            published_by_id=admin.id, published_at=datetime.utcnow(),
            reviewed_at=datetime.utcnow(),
        )
        circular.eligibility = CircularEligibility(
            branches_csv=item["branches"], semesters_csv=item["semesters"],
            minimum_cgpa=item["cgpa"], verification_status="reviewed",
        )
        db.session.add(circular)
        db.session.flush()
        db.session.add_all([
            CircularDeadline(circular_id=circular.id, deadline_type="submission_deadline",
                             deadline_date=item["deadline"], description="Submission deadline",
                             confidence="high", verification_status="reviewed"),
            CircularDeadline(circular_id=circular.id, deadline_type="event_date",
                             deadline_date=item["event"], description="Event date",
                             confidence="high", verification_status="reviewed"),
        ])
        db.session.add_all([
            CircularDocumentRequirement(circular_id=circular.id, document_name=name,
                                        description="Required for this submission.",
                                        verification_status="reviewed")
            for name in item["documents"]
        ])
        actions = [
            CircularAction(circular_id=circular.id, action_description=description,
                           due_date=item["deadline"], sort_order=index)
            for index, description in enumerate(item["actions"])
        ]
        db.session.add_all(actions)
        db.session.flush()
        query = StudentProfile.query
        if item["branches"]:
            query = query.filter(StudentProfile.branch.in_(item["branches"].split(",")))
        if item["semesters"]:
            query = query.filter(StudentProfile.semester.in_([int(value) for value in item["semesters"].split(",")]))
        for student in query.all():
            db.session.add(CircularRecipient(
                circular_id=circular.id, student_id=student.id,
                matching_status="selected",
                match_reason="Matches the published branch and semester eligibility.",
            ))
            for action in actions:
                db.session.add(StudentTask(
                    student_id=student.id, circular_id=circular.id,
                    action_id=action.id, task_description=action.action_description,
                    due_date=action.due_date,
                ))

def _create_draft_example(admin: User) -> None:
    body = """Student Innovation Showcase
All branches may register for the event. Registration closes on 20 April 2027. Submit a one-page project abstract."""
    circular = Circular(title="Draft: Student Innovation Showcase", original_filename="showcase-draft.txt", stored_file_path=_write_demo_file("showcase-draft.txt", body), source_type="plain_text", extracted_text=body, generated_summary="DEMO / MOCK AI OUTPUT — all branches may register for the innovation showcase.", detailed_summary="This draft has not been published and is therefore invisible to students.", ai_mode="mock", processing_status="ANALYZED", publication_status="PENDING_REVIEW", uploaded_by_id=admin.id)
    circular.eligibility = CircularEligibility(verification_status="needs_review")
    db.session.add(circular)


if __name__ == "__main__":
    create_demo_data(deployment="--deployment" in sys.argv)
