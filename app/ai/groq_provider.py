from __future__ import annotations

import json


class GroqProvider:
    """Groq chat-completions adapter. Keeps provider-specific SDK details isolated."""

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key.strip()
        self.model = model.strip()

    def generate(self, prompt: str) -> dict:
        if not self.api_key:
            raise RuntimeError("Groq API key is missing. Add GROQ_API_KEY to your local .env file.")
        if not self.model:
            raise RuntimeError("Groq model is not configured. Set GROQ_MODEL in your .env file.")

        try:
            from groq import Groq
        except ImportError as exc:
            raise RuntimeError("The Groq SDK is missing. Run: pip install -r requirements.txt") from exc

        try:
            client = Groq(api_key=self.api_key, timeout=25.0, max_retries=0)
            response = client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0,
                max_completion_tokens=4096,
            )
        except Exception as exc:
            message = str(exc).lower()
            if "401" in message or "authentication" in message or "invalid_api_key" in message:
                raise RuntimeError("Groq rejected the API key. Check GROQ_API_KEY in your local .env file.") from exc
            if "403" in message or "permission" in message:
                raise RuntimeError("Groq denied this request (HTTP 403). Check model access and Groq project limits.") from exc
            if "429" in message or "rate_limit" in message:
                raise RuntimeError("Groq rate limit reached. Wait briefly and retry the analysis.") from exc
            if "timeout" in message or "timed out" in message:
                raise RuntimeError("Groq did not respond within 25 seconds. Retry the analysis.") from exc
            raise RuntimeError(f"Groq request failed ({exc.__class__.__name__}). Check model access and network connection.") from exc

        if not response.choices:
            raise RuntimeError("Groq returned no completion choices. Retry the analysis.")
        response_text = response.choices[0].message.content
        if not response_text or not response_text.strip():
            raise RuntimeError("Groq returned no JSON content. Retry the analysis.")
        try:
            payload = json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Groq returned malformed JSON. The original circular text is preserved; retry the analysis.") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Groq returned an unexpected response format. Expected a JSON object.")
        return payload
