ANALYSIS_PROMPT = """You analyze a college circular. Use ONLY the supplied circular text.
Never invent facts, dates, documents, fees, eligibility, or actions. Preserve exclusions.
Return valid JSON with title, summary, detailed_summary, eligibility, required_documents,
deadlines, actions, warnings, uncertainties. Include source_evidence in each deadline/action where possible.
Use empty arrays or null when information is absent or uncertain.

CIRCULAR TEXT:
{circular_text}
"""
