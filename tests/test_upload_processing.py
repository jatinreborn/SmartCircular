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
