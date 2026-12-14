import pytest

from app.ai import service
from app.ai.schemas import validate_analysis
from app.services.information_extractor import extract_candidates


class FakeGeminiProvider:
    def __init__(self, api_key, model):
        assert api_key == "test-key"
        assert model == "gemini-test-model"

    def generate(self, prompt):
        assert "CIRCULAR TEXT:" in prompt
        return {
            "title": "Project Presentation",
            "summary": "Semester 5 CSE students must present their projects.",
            "detailed_summary": "The circular explains the project presentation requirements.",
            "eligibility": ["CSE", "Semester 5"],
            "required_documents": ["Project report"],
            "deadlines": [{"date": "2026-12-12", "type": "submission_deadline"}],
            "actions": [{"task": "Submit the project report."}],
            "warnings": [],
            "uncertainties": [],
        }


def test_live_gemini_analysis_returns_validated_summary(app, monkeypatch):
    monkeypatch.setattr(service, "GeminiProvider", FakeGeminiProvider)
    app.config.update(GEMINI_API_KEY="test-key", GEMINI_MODEL="gemini-test-model", AI_ENABLED=True, AI_PROVIDER="gemini")
    with app.app_context():
        analysis, mode = service.analyze_circular(
            "CSE semester 5 students must submit the project report.",
            extract_candidates("CSE semester 5 students must submit the project report."),
        )
    assert mode == "gemini"
    assert analysis.title == "Project Presentation"
    assert "Semester 5" in analysis.summary


def test_gemini_provider_failure_is_not_silently_changed_to_mock(app, monkeypatch):
    class BrokenProvider(FakeGeminiProvider):
        def generate(self, prompt):
            raise RuntimeError("Gemini rejected the API key.")
    monkeypatch.setattr(service, "GeminiProvider", BrokenProvider)
    app.config.update(GEMINI_API_KEY="test-key", GEMINI_MODEL="gemini-test-model", AI_ENABLED=True, AI_PROVIDER="gemini")
    with app.app_context(), pytest.raises(service.AIAnalysisError, match="Gemini rejected"):
        service.analyze_circular("Circular text", extract_candidates("Circular text"))


def test_gemini_schema_rejects_invalid_checklist_items():
    with pytest.raises(ValueError, match="actions"):
        validate_analysis({
            "summary": "A valid summary.",
            "actions": ["This should be a JSON object, not a string."],
        })


def test_gemini_schema_requires_a_student_facing_summary():
    with pytest.raises(ValueError, match="student-facing summary"):
        validate_analysis({"summary": "   "})
