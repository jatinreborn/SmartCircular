from io import BytesIO

from app.extensions import db
from app.models import Circular, User


def test_upload_saves_extracted_draft_without_waiting_for_gemini(app, client, monkeypatch):
    with app.app_context():
        admin = User(email="admin@test.local", role="admin")
        admin.set_password("secret")
        db.session.add(admin)
        db.session.commit()

    client.post("/login", data={"email": "admin@test.local", "password": "secret"})

    def unexpected_ai_call(*_args, **_kwargs):
        raise AssertionError("AI generation must not run inside the upload request")

    monkeypatch.setattr("app.routes.admin.analyze_circular", unexpected_ai_call)
    response = client.post(
        "/admin/circulars/upload",
        data={
            "document": (BytesIO(b"CSE semester 5 students must submit the application by 15 March 2027."), "notice.txt"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    with app.app_context():
        circular = Circular.query.one()
        assert circular.source_type == "plain_text"
        assert "15 March 2027" in circular.extracted_text
        assert circular.processing_status == "TEXT_EXTRACTED"
        assert circular.publication_status == "PENDING_REVIEW"
        assert circular.generated_summary is None



def test_admin_can_edit_extracted_deadline(app, client):
    from datetime import date
    from app.models import CircularDeadline

    with app.app_context():
        admin = User(email="deadline-admin@test.local", role="admin")
        admin.set_password("secret")
        db.session.add(admin)
        db.session.flush()
        circular = Circular(
            title="Grant notice", original_filename="notice.txt", stored_file_path="notice.txt",
            source_type="plain_text", extracted_text="Submit by 15 March 2027.",
            uploaded_by_id=admin.id,
        )
        db.session.add(circular)
        db.session.flush()
        deadline = CircularDeadline(
            circular_id=circular.id, deadline_type="submission_deadline",
            deadline_date=date(2027, 3, 15), source_text="Submit by 15 March 2027.",
            confidence="high", verification_status="needs_review",
        )
        db.session.add(deadline)
        db.session.commit()
        circular_id, deadline_id = circular.id, deadline.id

    client.post("/login", data={"email": "deadline-admin@test.local", "password": "secret"})
    response = client.post(
        f"/admin/circulars/{circular_id}/deadlines/{deadline_id}",
        data={
            "deadline_date": "2027-03-18",
            "deadline_type": "submission_deadline",
            "description": "Final application submission",
        },
    )
    assert response.status_code == 302

    with app.app_context():
        updated = db.session.get(CircularDeadline, deadline_id)
        assert updated.deadline_date == date(2027, 3, 18)
        assert updated.description == "Final application submission"
        assert updated.verification_status == "reviewed"
        assert updated.source_text == "Submit by 15 March 2027."
