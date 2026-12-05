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
    for key in ("summary", "detailed_summary"):
        if key in payload and not isinstance(payload[key], str):
            raise ValueError(f"{key} must be text.")
    for key in ("eligibility", "required_documents", "deadlines", "actions", "warnings", "uncertainties"):
        if key in payload and not isinstance(payload[key], list):
            raise ValueError(f"{key} must be a list.")
    return Analysis(
        title=payload.get("title"), summary=payload.get("summary", ""),
        detailed_summary=payload.get("detailed_summary", ""),
        eligibility=payload.get("eligibility", []), required_documents=payload.get("required_documents", []),
        deadlines=payload.get("deadlines", []), actions=payload.get("actions", []),
        warnings=payload.get("warnings", []), uncertainties=payload.get("uncertainties", []),
    )
