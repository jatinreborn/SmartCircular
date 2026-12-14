from __future__ import annotations

import json
import time


class GeminiProvider:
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

        client = genai.Client(api_key=self.api_key, http_options=types.HttpOptions(timeout=30000))
        response = None
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0,
                        max_output_tokens=4096,
                    ),
                )
                break
            except Exception as exc:
                message = str(exc).lower()
                # Quota/rate-limit errors should fail immediately; retrying 429s
                # wastes time and can worsen a provider-side rate limit.
                if "resource_exhausted" in message or "429" in message or "quota" in message:
                    raise RuntimeError("Gemini quota or rate limit reached. Check your AI Studio usage limits and try again later.") from exc

                transient = any(token in message for token in ("500", "502", "503", "504", "unavailable", "deadline"))
                if transient and attempt < 2:
                    time.sleep(1.5 * (2 ** attempt))
                    continue
                if "api_key_invalid" in message or "api key not valid" in message or "unauthenticated" in message:
                    raise RuntimeError("Gemini rejected the API key. Check GEMINI_API_KEY in .env and confirm it is an active Gemini API key.") from exc
                if "not_found" in message or ("model" in message and "not found" in message):
                    raise RuntimeError(f"Gemini model '{self.model}' is unavailable to this API key. Set GEMINI_MODEL to a model enabled for your project.") from exc
                if transient:
                    raise RuntimeError("Gemini is temporarily unavailable or took too long to respond after three attempts. Retry the analysis in a moment.") from exc
                raise RuntimeError(f"Gemini request failed ({exc.__class__.__name__}). Check the API key, model access, and network connection.") from exc

        response_text = getattr(response, "text", None)
        if not response_text or not response_text.strip():
            raise RuntimeError("Gemini returned an empty response. Retry the analysis.")
        try:
            payload = json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Gemini returned malformed JSON. Retry the analysis; the original circular text is preserved.") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Gemini returned an unexpected response format. Expected a JSON object.")
        return payload
