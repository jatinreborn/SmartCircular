from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Analysis:
    title: str | None = None
    summary: str = ""
    detailed_summary: str = ""
    eligibility: list[str] = field(default_factory=list)
    required_documents: list[str] = field(default_factory=list)
    deadlines: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_analysis(payload: dict[str, Any]) -> Analysis:
    if not isinstance(payload, dict):
        raise ValueError("Analysis response must be a JSON object.")

    title = payload.get("title")
    if title is not None and not isinstance(title, str):
        raise ValueError("title must be text or null.")

    for key in ("summary", "detailed_summary"):
        if not isinstance(payload.get(key, ""), str):
            raise ValueError(f"{key} must be text.")

    for key in ("eligibility", "required_documents", "warnings", "uncertainties"):
        value = payload.get(key, [])
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
            raise ValueError(f"{key} must be a list of text values.")

    for key in ("deadlines", "actions"):
        value = payload.get(key, [])
        if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
            raise ValueError(f"{key} must be a list of JSON objects.")

    summary = payload.get("summary", "").strip()
    detailed_summary = payload.get("detailed_summary", "").strip()
    if not summary:
        raise ValueError("Gemini did not provide a student-facing summary.")

    return Analysis(
        title=title.strip() if title else None,
        summary=summary,
        detailed_summary=detailed_summary,
        eligibility=payload.get("eligibility", []),
        required_documents=payload.get("required_documents", []),
        deadlines=payload.get("deadlines", []),
        actions=payload.get("actions", []),
        warnings=payload.get("warnings", []),
        uncertainties=payload.get("uncertainties", []),
    )
