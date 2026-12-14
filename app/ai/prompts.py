ANALYSIS_PROMPT = """You are preparing a concise student-facing explanation of a college circular.

Use ONLY the source text. Do not invent or infer dates, eligibility, documents, fees,
contact details, or actions. Preserve important conditions and exceptions. If unclear,
state that the administrator must verify the detail.

Return one valid JSON object with exactly two string fields:
{
  "summary": "A clear student-facing summary in 2-3 concise sentences.",
  "detailed_summary": "A concise explanation of the notice purpose, who it applies to,
  what students must do, and important conditions. Use only explicit source facts."
}

Do not classify the circular's issue date as a deadline or turn an event date into a
submission deadline. Do not claim documents are mandatory unless explicitly required.
Eligibility, dates, documents and actions are extracted locally and reviewed separately.
The administrator verifies and edits this wording before publication.

CIRCULAR TEXT:
{circular_text}
"""
