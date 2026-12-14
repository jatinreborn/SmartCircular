from __future__ import annotations

from flask import current_app

from ..services.information_extractor import StructuredExtraction
from .gemini_provider import GeminiProvider
from .groq_provider import GroqProvider
from .prompts import ANALYSIS_PROMPT
from .schemas import Analysis, validate_analysis


class AIAnalysisError(Exception):
    pass


def analyze_circular(text: str, candidates: StructuredExtraction) -> tuple[Analysis, str]:
    """Returns (analysis, provider-mode); real-provider failures never become mock output."""
    enabled = current_app.config["AI_ENABLED"]
    provider = current_app.config["AI_PROVIDER"].strip().lower()

    if provider == "groq":
        key = current_app.config["GROQ_API_KEY"]
        model = current_app.config["GROQ_MODEL"]
        mode = "groq"
        adapter = GroqProvider
    elif provider == "gemini":
        key = current_app.config["GEMINI_API_KEY"]
        model = current_app.config["GEMINI_MODEL"]
        mode = "gemini"
        adapter = GeminiProvider
    else:
        raise AIAnalysisError(f"Unsupported AI provider '{provider}'. Choose 'groq' or 'gemini'.")

    if not enabled or not key:
        return _mock_analysis(candidates), "mock"

    # Keep the prompt bounded for predictable demo response times.
    prompt = ANALYSIS_PROMPT.replace("{circular_text}", text[:30000])
    try:
        payload = adapter(key, model).generate(prompt)
        return validate_analysis(payload), mode
    except (RuntimeError, ValueError, TimeoutError) as exc:
        raise AIAnalysisError(str(exc)) from exc

