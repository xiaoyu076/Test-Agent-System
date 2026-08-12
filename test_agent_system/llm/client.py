from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Dict, List
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_API_VERSION = "2024-02-15-preview"


@dataclass
class LLMClient:
    provider: str
    model: str
    api_key: str = ""
    base_url: str | None = None
    timeout_seconds: int = 60
    max_retries: int = 1
    api_version: str = DEFAULT_API_VERSION

    def __post_init__(self) -> None:
        self.provider = self.provider.strip().lower()
        self.model = self.model.strip()
        self.api_key = self.api_key.strip()
        if self.provider not in {"openai", "azure", "local"}:
            raise ValueError(f"Unsupported LLM provider: {self.provider}")
        if not self.model:
            raise ValueError("LLM model is required")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if self.max_retries < 0:
            raise ValueError("max_retries cannot be negative")
        if self.provider == "openai" and not self.api_key:
            raise ValueError("OPENAI_API_KEY is required for provider=openai")
        if self.provider == "azure" and not self.base_url:
            raise ValueError("base_url is required for provider=azure")
        if self.provider == "local" and not self.base_url:
            raise ValueError("base_url is required for provider=local")

    def generate_json(
        self,
        prompt: str,
        payload: Dict[str, Any],
        schema_name: str,
        schema: Dict[str, Any],
        system_prompt: str | None = None,
    ) -> Dict[str, Any]:
        system_text = system_prompt or "You are a test automation assistant. Return JSON only."
        user_text = self._build_user_prompt(prompt, payload)
        response_formats: List[Dict[str, Any]] = [
            {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "schema": schema,
                    "strict": True,
                },
            },
            {"type": "json_object"},
        ]

        last_error: Exception | None = None
        for response_format in response_formats:
            try:
                raw_content = self._call_chat_completion(system_text, user_text, response_format)
                return self._extract_json(raw_content)
            except Exception as exc:
                last_error = exc

        raise RuntimeError(f"LLM JSON generation failed: {last_error}") from last_error

    def _call_chat_completion(self, system_text: str, user_text: str, response_format: Dict[str, Any]) -> str:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_text},
                {"role": "user", "content": user_text},
            ],
            "temperature": 0,
            "response_format": response_format,
        }
        response = self._request_json(body)
        content = self._extract_content(response)
        if not content:
            raise RuntimeError("LLM response did not contain message content")
        return content

    def _request_json(self, body: Dict[str, Any]) -> Dict[str, Any]:
        url = self._build_url()
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.provider == "azure":
            headers["api-key"] = self.api_key
        elif self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        request = Request(url, data=payload, headers=headers, method="POST")
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with urlopen(request, timeout=self.timeout_seconds) as response:
                    response_text = response.read().decode("utf-8")
                    return json.loads(response_text)
            except HTTPError as exc:
                error_text = exc.read().decode("utf-8", errors="ignore")
                last_error = RuntimeError(
                    f"HTTP {exc.code} calling LLM endpoint: {error_text or exc.reason}"
                )
            except URLError as exc:
                last_error = RuntimeError(f"Failed to reach LLM endpoint: {exc.reason}")

            if attempt < self.max_retries:
                time.sleep(min(2**attempt, 2))

        raise last_error or RuntimeError("LLM request failed")

    def _build_url(self) -> str:
        if self.provider == "azure":
            base_url = self.base_url.rstrip("/")
            deployment = quote(self.model, safe="")
            return f"{base_url}/openai/deployments/{deployment}/chat/completions?api-version={quote(self.api_version, safe='')}"

        base_url = (self.base_url or DEFAULT_OPENAI_BASE_URL).rstrip("/")
        return f"{base_url}/chat/completions"

    def _build_user_prompt(self, prompt: str, payload: Dict[str, Any]) -> str:
        return (
            f"{prompt.strip()}\n\n"
            "Input JSON:\n"
            f"{json.dumps(payload, ensure_ascii=False, indent=2)}\n\n"
            "Return valid JSON only."
        )

    def _extract_content(self, response: Dict[str, Any]) -> str:
        if isinstance(response.get("output_text"), str) and response["output_text"].strip():
            return response["output_text"].strip()

        choices = response.get("choices")
        if isinstance(choices, list) and choices:
            message = choices[0].get("message", {})
            content = message.get("content")
            if isinstance(content, str):
                return content.strip()
            if isinstance(content, list):
                parts = []
                for item in content:
                    if isinstance(item, dict) and item.get("type") == "text":
                        text = item.get("text")
                        if isinstance(text, str):
                            parts.append(text)
                return "".join(parts).strip()
        raise RuntimeError("LLM response structure is unsupported")

    def _extract_json(self, content: str) -> Dict[str, Any]:
        text = content.strip()
        if text.startswith("```"):
            text = self._strip_code_fence(text)

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}")
            if start == -1 or end == -1 or end <= start:
                raise
            data = json.loads(text[start : end + 1])

        if not isinstance(data, dict):
            raise ValueError("LLM JSON response must be an object")
        return data

    def _strip_code_fence(self, text: str) -> str:
        stripped = text.strip()
        if stripped.startswith("```"):
            stripped = stripped[3:]
        if stripped.startswith("json"):
            stripped = stripped[4:]
        stripped = stripped.strip()
        if stripped.endswith("```"):
            stripped = stripped[:-3]
        return stripped.strip()
