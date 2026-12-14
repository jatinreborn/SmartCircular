from __future__ import annotations

import json


class GeminiProvider:
    # A local demo should not block for Google's default long network timeout.
    # On any provider failure, the caller immediately switches to the local
    # source-based draft. Retrying 429/quota errors cannot restore quota.
    REQUEST_TIMEOUT_MS = 8000

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key.strip()
        self.model = model.strip()

    def generate(self, prompt: str) -> dict:
        if not self.api_key:
            raise RuntimeError("Gemini API key is missing. Add GEMINI_API_KEY to your local .env file.")
        if not self.model:
            raise RuntimeError("Gemini model is not configured. Set GEMINI_MODEL in your .env file.")

        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise RuntimeError("The Google GenAI SDK is missing. Run: pip install -r requirements.txt") from exc

        client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(timeout=self.REQUEST_TIMEOUT_MS),
        )
        try:
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0,
                    max_output_tokens=700,
                ),
            )
        except Exception as exc:
            message = str(exc).lower()
            if any(token in message for token in ("resource_exhausted", "429", "quota", "rate limit")):
                raise RuntimeError(
                    "Gemini quota or rate limit reached. Switched to the local source-based draft."
                ) from exc
            if "api_key_invalid" in message or "api key not valid" in message or "unauthenticated" in message:
                raise RuntimeError(
                    "Gemini rejected the API key. Check GEMINI_API_KEY in .env."
                ) from exc
            if "not_found" in message or ("model" in message and "not found" in message):
                raise RuntimeError(
                    f"Gemini model '{self.model}' is unavailable to this API key. "
                    "Choose a model enabled for your project."
                ) from exc
            if any(token in message for token in ("500", "502", "503", "504", "unavailable", "deadline", "timeout")):
                raise RuntimeError(
                    "Gemini timed out or is temporarily unavailable. Switched to the local source-based draft."
                ) from exc
            raise RuntimeError(
                f"Gemini request failed ({exc.__class__.__name__}). Switched to the local source-based draft."
            ) from exc

        response_text = getattr(response, "text", None)
        if not response_text or not response_text.strip():
            raise RuntimeError("Gemini returned an empty response. The local source-based draft will be used.")
        try:
            payload = json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Gemini returned malformed JSON. The local source-based draft will be used.") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Gemini returned an unexpected response format. The local source-based draft will be used.")
        return payload
