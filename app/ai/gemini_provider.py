from __future__ import annotations

import json


class GeminiProvider:
    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    def generate(self, prompt: str) -> dict:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise RuntimeError("The Google GenAI SDK is not installed.") from exc
        client = genai.Client(api_key=self.api_key)
        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0),
        )
        if not response.text:
            raise RuntimeError("The AI provider returned an empty response.")
        return json.loads(response.text)
