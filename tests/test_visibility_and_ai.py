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


def test_local_fallback_uses_only_source_sentences():
    from app.ai.service import local_fallback_analysis

    source = (
        "The Student Project Grant supports undergraduate teams. "
        "Eligible students must belong to CSE or AIDS branches. "
        "Submit the application by 22 January 2027."
    )
    analysis = local_fallback_analysis(source)
    assert "Student Project Grant" in analysis.summary
    assert "22 January 2027" in analysis.summary
    assert "configured AI provider was unavailable" in analysis.warnings[0]


def test_gemini_quota_error_fails_fast_without_retry(monkeypatch):
    import sys
    import types as pytypes

    from app.ai.gemini_provider import GeminiProvider

    calls = {"count": 0, "timeout": None}

    class FakeModels:
        def generate_content(self, **kwargs):
            calls["count"] += 1
            raise RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded")

    class FakeClient:
        def __init__(self, *, api_key, http_options):
            calls["timeout"] = http_options.timeout
            self.models = FakeModels()

    fake_genai = pytypes.ModuleType("google.genai")
    fake_genai.Client = FakeClient
    fake_types = pytypes.ModuleType("google.genai.types")
    fake_types.HttpOptions = lambda **kwargs: pytypes.SimpleNamespace(**kwargs)
    fake_types.GenerateContentConfig = lambda **kwargs: kwargs
    fake_google = pytypes.ModuleType("google")
    fake_google.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)

    provider = GeminiProvider("test-key", "test-model")
    try:
        provider.generate("test prompt")
    except RuntimeError as exc:
        assert "quota" in str(exc).lower()
    else:
        raise AssertionError("quota error should be surfaced immediately")

    assert calls["count"] == 1
    assert calls["timeout"] == 8000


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
