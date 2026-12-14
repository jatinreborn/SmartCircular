from __future__ import annotations

from flask import current_app

from ..services.information_extractor import StructuredExtraction
from .gemini_provider import GeminiProvider
from .prompts import ANALYSIS_PROMPT
from .schemas import Analysis, validate_analysis


class AIAnalysisError(Exception):
    pass


def analyze_circular(text: str, candidates: StructuredExtraction) -> tuple[Analysis, str]:
    """Returns (analysis, provider-mode). Real-provider failure is never hidden as mock output."""
    key = current_app.config["GEMINI_API_KEY"]
    enabled = current_app.config["AI_ENABLED"]
    if not enabled or not key:
        return _mock_analysis(candidates), "mock"
    if current_app.config["AI_PROVIDER"].lower() != "gemini":
        raise AIAnalysisError("The configured AI provider is not supported.")
    try:
        # Use literal replacement: str.format() would interpret the JSON braces
        # in ANALYSIS_PROMPT as formatting fields and raise a KeyError.
        prompt = ANALYSIS_PROMPT.replace("{circular_text}", text[:50000])
        payload = GeminiProvider(key, current_app.config["GEMINI_MODEL"]).generate(prompt)
        return validate_analysis(payload), "gemini"
    except (RuntimeError, ValueError, TimeoutError) as exc:
        raise AIAnalysisError(str(exc)) from exc


def _mock_analysis(candidates: StructuredExtraction) -> Analysis:
    title = candidates.title or "Untitled circular"
    eligibility = []
    if candidates.branches:
        eligibility.append("Branches: " + ", ".join(candidates.branches))
    if candidates.semesters:
        eligibility.append("Semesters: " + ", ".join(map(str, candidates.semesters)))
    if candidates.minimum_cgpa is not None:
        eligibility.append(f"Minimum CGPA: {candidates.minimum_cgpa:.2f}")
    return Analysis(
        title=title,
        summary="DEMO / MOCK AI OUTPUT — review this draft against the original circular before publishing.",
        detailed_summary="A real AI request was not made because no usable Gemini API key is configured. Candidate facts below were derived locally from the circular text.",
        eligibility=eligibility,
        required_documents=[name for name, _ in candidates.documents],
        deadlines=[{"date": str(item.value) if item.value else None, "type": item.kind, "source_evidence": item.source_text} for item in candidates.dates],
        actions=[{"task": action, "source_evidence": source} for action, source in candidates.actions],
        warnings=candidates.warnings,
        uncertainties=["This is labelled demo/mock output and requires administrator verification."],
    )


def local_fallback_analysis(text: str) -> Analysis:
    """Build a transparent extractive draft without calling an external AI service."""
    import re

    normalized = re.sub(r"[ \t]+", " ", text.replace("\\r", "\\n"))
    units = [part.strip(" \\t-•") for part in re.split(r"(?<=[.!?])\\s+|\\n+", normalized) if len(part.strip()) >= 24]
    # Keep source wording intact; select action/eligibility/date-bearing sentences first.
    priority = ("submit", "apply", "register", "deadline", "eligible", "eligibility", "semester", "branch", "cgpa", "attend", "bring", "event", "held on", "before")
    chosen = []
    for unit in sorted(enumerate(units), key=lambda pair: (not any(word in pair[1].lower() for word in priority), pair[0])):
        sentence = unit[1]
        if sentence.lower() not in {item.lower() for item in chosen}:
            chosen.append(sentence)
        if len(chosen) >= 3:
            break
    if not chosen:
        excerpt = re.sub(r"\\s+", " ", text).strip()[:500]
        chosen = [excerpt] if excerpt else ["No readable source text was available for a local draft."]
    detailed_units = units[:8] or chosen
    return Analysis(
        summary=" ".join(chosen),
        detailed_summary=" ".join(detailed_units),
        warnings=["Gemini was unavailable. This draft quotes selected source text; verify and edit it before publication."],
        uncertainties=["This is an extractive local fallback, not an AI-generated summary."],
    )
