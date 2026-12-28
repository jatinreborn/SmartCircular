from datetime import datetime

from app.extensions import db
from app.models import Circular, CircularAction, CircularRecipient, StudentProfile, StudentTask, User
from app.services.circular_service import publish_circular


def test_publication_creates_tasks_once(app):
    with app.app_context():
        admin = User(email="admin@test.local", role="admin"); admin.set_password("secret")
        learner = User(email="student@test.local", role="student"); learner.set_password("secret")
        db.session.add_all([admin, learner]); db.session.flush()
        student = StudentProfile(user_id=learner.id, full_name="Student", usn="TEST001", branch="CSE", semester=5, academic_year="2026", cgpa=8.0)
        db.session.add(student); db.session.flush()
        circular = Circular(title="Test", original_filename="test.txt", stored_file_path="test.txt", source_type="plain_text", generated_summary="Reviewed", uploaded_by_id=admin.id)
        db.session.add(circular); db.session.flush()
        action = CircularAction(circular_id=circular.id, action_description="Apply")
        db.session.add_all([action, CircularRecipient(circular_id=circular.id, student_id=student.id, matching_status="selected")]); db.session.commit()
        circular.reviewed_at = datetime(2026, 1, 1)
        circular.processing_status = "PENDING_REVIEW"
        publish_circular(circular, admin.id); db.session.commit()
        assert circular.publication_status == "PUBLISHED" and StudentTask.query.count() == 1
