from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class GroqProvider:
    """Small OpenAI-compatible Groq client using only the Python standard library."""

    ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
    TIMEOUT_SECONDS = 12

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key.strip()
        self.model = model.strip()

    def generate(self, prompt: str) -> dict:
        if not self.api_key:
            raise RuntimeError("Groq API key is missing. Add GROQ_API_KEY to your .env file.")
        if not self.model:
            raise RuntimeError("Groq model is not configured. Set GROQ_MODEL in your .env file.")

        body = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": "Return only the requested JSON object. Do not use markdown fences."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "max_tokens": 700,
            "response_format": {"type": "json_object"},
        }).encode("utf-8")
        request = Request(
            self.ENDPOINT,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.TIMEOUT_SECONDS) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            if exc.code == 429:
                raise RuntimeError(f"Groq rate limit reached: {detail}") from exc
            raise RuntimeError(f"Groq API returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Groq request failed or timed out: {exc}") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise RuntimeError("Groq returned an invalid response.") from exc

        try:
            content = payload["choices"][0]["message"]["content"]
            result = json.loads(content)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("Groq returned an empty or invalid JSON response.") from exc
        if not isinstance(result, dict):
            raise RuntimeError("Groq returned an unexpected response format.")
        return result
