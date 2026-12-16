"""Groq multi-model fallback gateway with Pydantic validation and free-tier quota telemetry."""

import inspect
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, TypeVar

import httpx
from groq import AsyncGroq, RateLimitError
from pydantic import BaseModel, ValidationError

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)


@dataclass
class RateLimitTelemetry:
    """Tracks free-tier token burn, remaining quota headers, and fallback events."""

    active_model: str = "openai/gpt-oss-120b"
    total_requests: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    fallback_count: int = 0
    rate_limit_hits: int = 0
    remaining_requests: int | None = None
    remaining_tokens: int | None = None
    last_reset_seconds: float | None = None
    model_cooldowns: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "active_model": self.active_model,
            "total_requests": self.total_requests,
            "total_prompt_tokens": self.total_prompt_tokens,
            "total_completion_tokens": self.total_completion_tokens,
            "total_tokens": self.total_prompt_tokens + self.total_completion_tokens,
            "fallback_count": self.fallback_count,
            "rate_limit_hits": self.rate_limit_hits,
            "remaining_requests": self.remaining_requests,
            "remaining_tokens": self.remaining_tokens,
            "last_reset_seconds": self.last_reset_seconds,
        }


def extract_and_repair_json(raw_text: str) -> dict[str, Any]:
    """Strip markdown fences and extract the first valid JSON object from LLM output."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    brace_match = re.search(r"\{[\s\S]*\}", cleaned)
    if brace_match:
        candidate = brace_match.group(0)
        # Remove trailing commas before } or ]
        candidate = re.sub(r",\s*([}\]])", r"\1", candidate)
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("Unable to extract valid JSON object from model response")


class GroqGateway:
    """Resilient Groq + Gemini fallback client with live free-tier rate-limit monitoring."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.telemetry = RateLimitTelemetry(active_model=self.settings.groq_primary_model)
        self._client = (
            AsyncGroq(api_key=self.settings.groq_api_key)
            if self.settings.groq_api_key and not self.settings.groq_api_key.startswith("gsk_your_")
            else None
        )

    def _model_cascade(self) -> list[str]:
        return [
            self.settings.groq_primary_model,
            self.settings.groq_secondary_model,
            self.settings.groq_fast_fallback_model,
            self.settings.groq_instant_model,
        ]

    def _update_rate_headers(self, headers: Any) -> None:
        if not headers:
            return
        rem_req = headers.get("x-ratelimit-remaining-requests")
        rem_tok = headers.get("x-ratelimit-remaining-tokens")
        if rem_req is not None:
            try:
                self.telemetry.remaining_requests = int(rem_req)
            except ValueError:
                pass
        if rem_tok is not None:
            try:
                self.telemetry.remaining_tokens = int(rem_tok)
            except ValueError:
                pass

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, str]:
        """Call Groq cascade (or Gemini fallback) and validate against Pydantic schema."""
        if self._client is None:
            raise RuntimeError("GROQ_API_KEY is not configured")

        now = time.monotonic()
        last_error: Exception | None = None
        schema_prompt = (
            f"{system_prompt}\n"
            f"Respond ONLY with a valid JSON object matching this schema: {json.dumps(schema.model_json_schema())}"
        )

        for idx, model in enumerate(self._model_cascade()):
            cooldown_until = self.telemetry.model_cooldowns.get(model, 0.0)
            if now < cooldown_until:
                continue

            try:
                self.telemetry.active_model = model
                raw_resp = await self._client.chat.completions.with_raw_response.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": schema_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.1,
                    max_tokens=1024,
                    response_format={"type": "json_object"},
                )
                self._update_rate_headers(raw_resp.headers)
                parsed_resp = raw_resp.parse()
                completion = await parsed_resp if inspect.isawaitable(parsed_resp) else parsed_resp
                self.telemetry.total_requests += 1
                if completion.usage:
                    self.telemetry.total_prompt_tokens += completion.usage.prompt_tokens or 0
                    self.telemetry.total_completion_tokens += completion.usage.completion_tokens or 0

                content = completion.choices[0].message.content or ""
                data = extract_and_repair_json(content)
                return schema.model_validate(data), model
            except RateLimitError as exc:
                self.telemetry.rate_limit_hits += 1
                self.telemetry.fallback_count += 1
                self.telemetry.model_cooldowns[model] = time.monotonic() + 30.0
                last_error = exc
            except (ValueError, ValidationError, json.JSONDecodeError) as exc:
                if idx > 0 or True:
                    self.telemetry.fallback_count += 1
                last_error = exc
            except Exception as exc:
                self.telemetry.fallback_count += 1
                last_error = exc

        if self.settings.gemini_api_key:
            return await self._call_gemini_fallback(system_prompt, user_prompt, schema)

        raise RuntimeError(f"All free-tier LLM tiers failed: {last_error}")

    async def _call_gemini_fallback(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, str]:
        model = self.settings.gemini_fallback_model
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={self.settings.gemini_api_key}"
        )
        payload = {
            "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            body = resp.json()
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        self.telemetry.active_model = model
        self.telemetry.total_requests += 1
        data = extract_and_repair_json(text)
        return schema.model_validate(data), model


_gateway_singleton: GroqGateway | None = None


def get_groq_gateway() -> GroqGateway:
    """Return shared GroqGateway instance so telemetry persists across requests."""
    global _gateway_singleton
    if _gateway_singleton is None:
        _gateway_singleton = GroqGateway()
    return _gateway_singleton
