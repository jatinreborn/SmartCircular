from __future__ import annotations

from flask import current_app

from ..services.information_extractor import StructuredExtraction
from .gemini_provider import GeminiProvider
from .groq_provider import GroqProvider
from .prompts import ANALYSIS_PROMPT
from .schemas import Analysis, validate_analysis


SOURCE_LIMIT = 30_000
PARTIAL_WARNING = ("Partial analysis. The provider received selected excerpts only. "
                   "Check omitted sections against the full original before publishing.")


def provider_source(text: str) -> str:
    """One bounded request with non-overlapping excerpts in source order."""
    if len(text) <= SOURCE_LIMIT:
        return text
    marker = "\n[Source section omitted. Do not infer missing details.]\n"
    width = (SOURCE_LIMIT - 2 * len(marker)) // 3
    middle = (len(text) - width) // 2
    return marker.join((text[:width], text[middle:middle + width], text[-width:]))


class AIAnalysisError(Exception):
    pass


def analyze_circular(text: str, candidates: StructuredExtraction) -> tuple[Analysis, str]:
    """Returns (analysis, provider-mode). Provider failure is surfaced to the local fallback."""
    if not current_app.config["AI_ENABLED"]:
        return _mock_analysis(candidates), "mock"

    provider_name = current_app.config["AI_PROVIDER"].strip().lower()
    prompt = ANALYSIS_PROMPT.replace("{circular_text}", provider_source(text))
    try:
        if provider_name == "groq":
            key = current_app.config["GROQ_API_KEY"]
            provider = GroqProvider(key, current_app.config["GROQ_MODEL"])
        elif provider_name == "gemini":
            key = current_app.config["GEMINI_API_KEY"]
            provider = GeminiProvider(key, current_app.config["GEMINI_MODEL"])
        else:
            raise AIAnalysisError(f"Unsupported AI provider: {provider_name or 'not configured'}.")
        if not key:
            raise AIAnalysisError(f"{provider_name.title()} API key is missing. Check your .env file.")
        payload = provider.generate(prompt)
        analysis = validate_analysis(payload)
        if len(text) > SOURCE_LIMIT:
            analysis.warnings.append(PARTIAL_WARNING)
        return analysis, provider_name
    except AIAnalysisError:
        raise
    except (RuntimeError, ValueError, TimeoutError) as exc:
        raise AIAnalysisError(str(exc)) from exc


def _mock_analysis(candidates: StructuredExtraction) -> Analysis:
    title = candidates.title or "Untitled circular"
    eligibility = []
    if candidates.branches:
        eligibility.append("Branches: " + ", ".join(candidates.branches))
    if candidates.semesters:
        eligibility.append("Semesters: " + ", ".join(map(str, candidates.semesters)))
    for side, comparator in (("minimum", ">"), ("maximum", "<")):
        value = getattr(candidates, side + "_cgpa")
        if value is not None:
            operator = comparator if getattr(candidates, side + "_exclusive") else comparator + "="
            eligibility.append(f"CGPA {operator} {value:g}")
    return Analysis(
        title=title,
        summary="DEMO / MOCK AI OUTPUT — review this draft against the original circular before publishing.",
        detailed_summary="A real AI request was not made because AI_ENABLED is false. Candidate facts below were derived locally from the circular text.",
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

    normalized = re.sub(r"[ \t]+", " ", text.replace("\r", "\n"))
    units = [
        part.strip(" \t-•")
        for part in re.split(r"(?<=[.!?])\s+|\n+", normalized)
        if len(part.strip()) >= 24
    ]
    priority = ("submit", "apply", "register", "deadline", "eligible", "eligibility", "semester", "branch", "cgpa", "attend", "bring", "event", "held on", "before")
    chosen = []
    for _, sentence in sorted(
        enumerate(units),
        key=lambda pair: (not any(word in pair[1].lower() for word in priority), pair[0]),
    ):
        if sentence.lower() not in {item.lower() for item in chosen}:
            chosen.append(sentence)
        if len(chosen) >= 3:
            break
    if not chosen:
        excerpt = re.sub(r"\s+", " ", text).strip()[:500]
        chosen = [excerpt] if excerpt else ["No readable source text was available for a local draft."]
    detailed_units = units[:8] or chosen
    return Analysis(
        summary=" ".join(chosen),
        detailed_summary=" ".join(detailed_units),
        warnings=["The configured AI provider was unavailable. This draft quotes selected source text; verify and edit it before publication."],
        uncertainties=["This is an extractive local fallback, not an AI-generated summary."],
    )
