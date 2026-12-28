"""Disposable synthetic faculty demo. Never initialize the configured database."""
from datetime import timedelta
from getpass import getpass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from app.extensions import db
from app.models import (Circular, CircularAction, CircularDeadline, CircularEligibility,
                        CircularRecipient, Engagement, StudentProfile, StudentTask, User)
from app.services.student_progress import india_today
from scripts.demo_phase3a import demo_app as archive_demo
from scripts.seed import build_student_records


def demo_app(folder, student_password, admin_password):
    app = archive_demo(folder, student_password)
    app.config.update(SESSION_COOKIE_NAME="phase3c_demo", SYNTHETIC_DEMO=True,
                      AI_PROVIDER="mock", GROQ_MODEL="demo", GEMINI_MODEL="demo")
    with app.app_context():
        admin = User.query.filter_by(role="admin").one()
        admin.is_active = True
        admin.set_password(admin_password)
        student = StudentProfile.query.one()
        student.cgpa = 8.4
        profiles = []
        for row in build_student_records()[:30]:
            account = User(role="student", email=row["email"], password_hash="disabled", is_active=False)
            profiles.append(StudentProfile(user=account, full_name=row["name"],
                            **{k: row[k] for k in ("usn", "branch", "semester", "academic_year", "cgpa", "section")}))
        today = india_today()
        # Use calendar months so short months and year boundaries keep three distinct buckets.
        recent = today - timedelta(days=1)
        prior = recent.replace(day=1) - timedelta(days=1)
        older = prior.replace(day=1) - timedelta(days=1)
        for index, notice in enumerate(Circular.query.order_by(Circular.id).all()):
            day = recent if index == 0 else (prior if index % 2 else older).replace(day=1)
            notice.published_at = notice.published_at.replace(year=day.year, month=day.month, day=day.day)
            notice.reviewed_at = notice.published_at
            original = notice.recipients[0]
            original.engagement = Engagement(tracked_from_start=True, saved=index in (0, 2))
            if index == 0:
                exam = today + timedelta(days=1)
                notice.deadlines.append(CircularDeadline(deadline_type="exam_date", deadline_date=exam,
                    description="Library skills assessment", verification_status="reviewed"))
                notice.extracted_text += f"\nOptional library skills assessment on {exam}."
                (Path(folder) / notice.stored_file_path).write_text(notice.extracted_text, encoding="utf-8")
            notice.content_hash = sha256((Path(folder) / notice.stored_file_path).read_bytes()).hexdigest()
            for number, profile in enumerate(profiles):
                opened = (number + index) % 5 < 2 + index % 3
                recipient = CircularRecipient(student=profile, matching_status="selected",
                                              created_at=notice.published_at)
                if number:
                    recipient.engagement = Engagement(tracked_from_start=True, unread=not opened,
                        first_opened_at=notice.published_at + timedelta(hours=1) if opened else None)
                notice.recipients.append(recipient)
                for order, action in enumerate(notice.actions):
                    done = opened and (order + number + index) % 3 != 0
                    db.session.add(StudentTask(student=profile, circular=notice, action=action,
                        task_description=action.action_description, due_date=action.due_date,
                        status="completed" if done else "pending",
                        completed_at=notice.published_at + timedelta(days=1) if done else None))

        day = today + timedelta(days=6)
        text = f"Semester 5 CSE students may submit a research proposal by {day}."
        path = Path(folder) / "fellowship.txt"
        path.write_text(text, encoding="utf-8")
        db.session.add(Circular(title="Research fellowship applications", uploaded_by_id=admin.id,
            original_filename=path.name, stored_file_path=path.name, source_type="plain_text",
            content_hash=sha256(path.read_bytes()).hexdigest(), extracted_text=text,
            publication_status="PENDING_REVIEW", processing_status="ANALYZED", ai_mode="mock",
            generated_summary=text, eligibility=CircularEligibility(branches_csv="CSE", semesters_csv="5"),
            actions=[CircularAction(action_description="Submit research proposal")],
            deadlines=[CircularDeadline(deadline_type="submission_deadline", deadline_date=day, source_text=text)]))
        db.session.commit()
    return app


if __name__ == "__main__":
    student = getpass("Choose a temporary password for archive@example.invalid: ")
    admin = getpass("Choose a different temporary password for staff@example.invalid: ")
    if not student or not admin or student == admin:
        raise SystemExit("Choose two distinct non-empty demo passwords.")
    with TemporaryDirectory() as folder:
        demo_app(folder, student, admin).run(host="127.0.0.1", port=5054, debug=False,
                                             threaded=False, use_reloader=False)
