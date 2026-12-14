from app.ai.schemas import validate_analysis
from app.ai.service import analyze_circular
from app.extensions import db
from app.models import Circular, CircularEligibility, CircularRecipient, StudentProfile, User
from app.services.information_extractor import extract_candidates


def _student_and_admin():
    admin = User(email="admin@test.local", role="admin"); admin.set_password("secret")
    learner = User(email="student@test.local", role="student"); learner.set_password("secret")
    db.session.add_all([admin, learner]); db.session.flush()
    profile = StudentProfile(user_id=learner.id, full_name="Student", usn="TEST001", branch="CSE", semester=5, academic_year="2026", cgpa=8.0)
    db.session.add(profile); db.session.flush()
    return admin, learner, profile


def test_mock_ai_is_explicit_when_no_key(app):
    with app.app_context():
        candidates = extract_candidates("CSE semester 5 students must apply by 15 March 2027.")
        analysis, mode = analyze_circular("CSE semester 5 students must apply by 15 March 2027.", candidates)
        assert mode == "mock" and "DEMO / MOCK" in analysis.summary


def test_invalid_ai_schema_is_rejected():
    try:
        validate_analysis({"summary": ["not text"]})
    except ValueError:
        pass
    else:
        raise AssertionError("invalid schema was accepted")


def test_student_cannot_open_unpublished_circular(app, client):
    with app.app_context():
        admin, learner, profile = _student_and_admin()
        circular = Circular(title="Draft", original_filename="draft.txt", stored_file_path="draft.txt", source_type="plain_text", generated_summary="Draft", uploaded_by_id=admin.id, publication_status="DRAFT")
        db.session.add(circular); db.session.flush()
        db.session.add(CircularRecipient(circular_id=circular.id, student_id=profile.id, matching_status="selected")); db.session.commit()
        circular_id = circular.id
    client.post("/login", data={"email": "student@test.local", "password": "secret"})
    assert client.get(f"/student/circulars/{circular_id}").status_code == 404



def test_groq_provider_is_selected_when_configured(app, monkeypatch):
    from app.ai.groq_provider import GroqProvider

    with app.app_context():
        app.config.update(
            AI_ENABLED=True,
            AI_PROVIDER="groq",
            GROQ_API_KEY="test-groq-key",
            GROQ_MODEL="openai/gpt-oss-120b",
        )
        monkeypatch.setattr(
            GroqProvider,
            "generate",
            lambda self, prompt: {
                "title": "Test circular",
                "summary": "Students should review this test notice.",
                "detailed_summary": "A test explanation.",
                "eligibility": [],
                "required_documents": [],
                "deadlines": [],
                "actions": [],
                "warnings": [],
                "uncertainties": [],
            },
        )
        candidates = extract_candidates("Students should review this notice.")
        analysis, mode = analyze_circular("Students should review this notice.", candidates)

        assert mode == "groq"
        assert analysis.summary == "Students should review this test notice."
