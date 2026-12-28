"""Run with python -m scripts.demo_phase3a. Only the disposable app is populated."""
from datetime import datetime, time, timedelta, timezone
from getpass import getpass
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory

from flask import Flask

from app import create_app
from app.extensions import db
from app.models import (Circular, CircularAction, CircularDeadline, CircularRecipient,
                        StudentProfile, StudentTask, User)
from app.services.student_progress import IST, india_today
from config import Config


def demo_app(folder: str, password: str) -> Flask:
    class DemoConfig(Config):
        SQLALCHEMY_DATABASE_URI = "sqlite://"
        UPLOAD_FOLDER = folder
        SECRET_KEY = token_hex(32)
        SESSION_COOKIE_NAME = "phase3a_demo"
        SESSION_COOKIE_SECURE = False
        AI_ENABLED = False
        GEMINI_API_KEY = GROQ_API_KEY = ""

    app = create_app(DemoConfig)
    with app.app_context():
        db.create_all()
        admin = User(email="staff@example.invalid", role="admin", is_active=False)
        admin.set_password(token_hex(32))
        user = User(email="archive@example.invalid", role="student")
        user.set_password(password)
        student = StudentProfile(user=user, full_name="Demo Student", usn="DEMO3A",
                                 branch="CSE", semester=5, academic_year="Demo")
        db.session.add_all([admin, student])
        db.session.flush()

        today = india_today()
        published = datetime.combine(today - timedelta(days=10), time(9), IST)
        published = published.astimezone(timezone.utc).replace(tzinfo=None)

        # Title, reviewed deadline offset, checklist (description, individual offset, done).
        examples = [
            ("Library workshop", 5, [("Reserve a seat", None, False)]),
            ("Robotics registration", 0, [("Register your team", None, False)]),
            ("Travel grant", -4, [("Attach receipts", None, True)]),
            ("Project exhibition", -2, [("Send abstract", None, True), ("Send poster", None, False)]),
            ("Alumni mentoring", -1, [("Request a mentor", None, False)]),
            ("Campus tour", None, []),
            ("Design challenge", -1, [("Submit concept", -1, False), ("Present prototype", 3, False)]),
            ("Survey closing notice", -3, []),
        ]
        for index, (title, offset, checklist) in enumerate(examples):
            filename = f"example-{index}.txt"
            notice = Circular(title=title, original_filename=filename, stored_file_path=filename,
                              source_type="plain_text", publication_status="PUBLISHED",
                              processing_status="APPROVED", uploaded_by_id=admin.id,
                              published_by_id=admin.id, published_at=published, reviewed_at=published)
            db.session.add(notice)
            notice.recipients.append(CircularRecipient(student=student, matching_status="selected"))
            event = offset is None
            day = today + timedelta(days=-2 if event else offset)
            notice.deadlines.append(CircularDeadline(
                deadline_type="event_date" if event else "submission_deadline",
                deadline_date=day, verification_status="reviewed"))
            lines = [f"Synthetic example · {title}",
                     f"Event on {day}. No submission required." if event else f"Submission deadline: {day}."]
            for order, (description, due_offset, done) in enumerate(checklist):
                due = today + timedelta(days=due_offset) if due_offset is not None else None
                lines.append(f"{description} by {due or day}.")
                action = CircularAction(circular=notice, action_description=description,
                                        due_date=due, sort_order=order)
                db.session.add(StudentTask(student=student, circular=notice, action=action,
                                           task_description=description, due_date=due,
                                           status="completed" if done else "pending",
                                           completed_at=published + timedelta(days=1) if done else None))
            notice.generated_summary = " ".join(lines[1:])
            notice.extracted_text = "\n".join(lines)
            with (Path(folder) / filename).open("x", encoding="utf-8") as document:
                document.write(notice.extracted_text)
        db.session.commit()
    return app


if __name__ == "__main__":
    password = getpass("Choose a temporary password for archive@example.invalid: ")
    if not password:
        raise SystemExit("Enter a non-empty demo password.")
    with TemporaryDirectory() as folder:
        demo_app(folder, password).run(host="127.0.0.1", port=5053, debug=False, use_reloader=False)
