"""Groq multi-model fallback gateway with Pydantic validation and free-tier quota telemetry."""

import inspect
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, TypeVar

import httpx
from groq import AsyncGroq, RateLimitError
from pydantic import BaseModel, ValidationError

from app.config import get_settings

logger = logging.getLogger(__name__)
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


def build_schema_prompt(system_prompt: str, schema: type[BaseModel]) -> str:
    """Format a concrete JSON field contract instead of a raw JSON Schema dump.

    Small reasoning models (e.g. gpt-oss-20b) often echo raw JSON Schema metadata
    when given `model_json_schema()` literally alongside json_object mode.
    """
    raw_schema = schema.model_json_schema()
    props = raw_schema.get("properties", {})
    required = raw_schema.get("required", [])
    example_obj: dict[str, Any] = {}
    constraints: list[str] = []

    for name, spec in props.items():
        if "enum" in spec:
            choices = " | ".join(json.dumps(v) for v in spec["enum"])
            example_obj[name] = spec.get("default", spec["enum"][0])
            constraints.append(f"- {name}: exact literal string, one of {choices}")
        elif spec.get("type") in ("number", "integer"):
            lo = spec.get("minimum")
            hi = spec.get("maximum")
            bounds = f" ({lo}..{hi})" if lo is not None or hi is not None else ""
            example_obj[name] = spec.get("default", 0.8 if spec["type"] == "number" else 1)
            constraints.append(f"- {name}: {spec['type']}{bounds}")
        else:
            min_len = spec.get("minLength")
            hint = f"min {min_len} chars" if min_len else "string"
            example_obj[name] = f"<{hint}>"
            constraints.append(f"- {name}: string ({hint})")

    return (
        f"{system_prompt}\n\n"
        "Respond ONLY with a single populated JSON object (NOT a JSON Schema definition) "
        "matching these exact field names and literal spellings:\n"
        f"Example shape: {json.dumps(example_obj)}\n"
        "Field constraints:\n"
        f"{chr(10).join(constraints)}\n"
        f"Required keys: {', '.join(required)}."
    )


class GroqGateway:
    """Resilient Groq + Gemini fallback client with live free-tier rate-limit monitoring."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.telemetry = RateLimitTelemetry(active_model=self.settings.groq_primary_model)
        self._client = (
            AsyncGroq(api_key=self.settings.groq_api_key, timeout=20.0, max_retries=1)
            if self.settings.groq_api_key and not self.settings.groq_api_key.startswith("gsk_your_")
            else None
        )

    def _model_cascade(self) -> list[str]:
        return list(
            dict.fromkeys(
                model
                for model in (
                    self.settings.groq_primary_model,
                    self.settings.groq_secondary_model,
                    self.settings.groq_fast_fallback_model,
                    self.settings.groq_instant_model,
                )
                if model
            )
        )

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
        schema_prompt = build_schema_prompt(system_prompt, schema)

        for model in self._model_cascade():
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
                    max_tokens=2048,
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
                logger.warning("Groq rate limit hit on %s: %s", model, exc)
                last_error = exc
            except (ValueError, ValidationError, json.JSONDecodeError) as exc:
                self.telemetry.fallback_count += 1
                logger.warning("Groq structured output validation failed on %s: %s", model, exc)
                last_error = exc
            except Exception as exc:
                self.telemetry.fallback_count += 1
                logger.warning("Groq request failed on %s: %s", model, exc)
                last_error = exc

        if self.settings.gemini_api_keys:
            return await self._call_gemini_fallback(schema_prompt, user_prompt, schema)

        raise RuntimeError(f"All free-tier LLM tiers failed: {last_error}")

    @staticmethod
    def _parse_retry_after(headers: Any, default_seconds: float = 30.0) -> float:
        raw = headers.get("retry-after") if headers else None
        if raw is None:
            return default_seconds
        try:
            return min(max(float(raw), 5.0), 120.0)
        except ValueError:
            return default_seconds

    async def _call_gemini_fallback(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, str]:
        model = self.settings.gemini_fallback_model
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent"
        )
        payload = {
            "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
        }
        now = time.monotonic()
        last_error: Exception | None = None

        async with httpx.AsyncClient(timeout=20.0) as client:
            for idx, api_key in enumerate(self.settings.gemini_api_keys):
                cooldown_key = f"gemini:key{idx + 1}:{model}"
                if now < self.telemetry.model_cooldowns.get(cooldown_key, 0.0):
                    continue

                try:
                    resp = await client.post(
                        url,
                        headers={"x-goog-api-key": api_key},
                        json=payload,
                    )
                    resp.raise_for_status()
                    body = resp.json()
                    text = body["candidates"][0]["content"]["parts"][0]["text"]
                    self.telemetry.active_model = model
                    self.telemetry.total_requests += 1
                    usage = body.get("usageMetadata") or {}
                    self.telemetry.total_prompt_tokens += usage.get("promptTokenCount", 0) or 0
                    self.telemetry.total_completion_tokens += usage.get("candidatesTokenCount", 0) or 0
                    data = extract_and_repair_json(text)
                    return schema.model_validate(data), model
                except httpx.HTTPStatusError as exc:
                    self.telemetry.fallback_count += 1
                    if exc.response.status_code == 429:
                        self.telemetry.rate_limit_hits += 1
                        cooldown_s = self._parse_retry_after(exc.response.headers)
                        self.telemetry.model_cooldowns[cooldown_key] = time.monotonic() + cooldown_s
                        logger.warning(
                            "Gemini rate limit (429) on key #%d (%s); cooling %.0fs and failing over",
                            idx + 1,
                            model,
                            cooldown_s,
                        )
                    else:
                        logger.warning(
                            "Gemini HTTP %s on key #%d (%s); failing over",
                            exc.response.status_code,
                            idx + 1,
                            model,
                        )
                    last_error = exc
                except (httpx.HTTPError, ValueError, ValidationError, json.JSONDecodeError, KeyError, IndexError) as exc:
                    self.telemetry.fallback_count += 1
                    logger.warning("Gemini fallback failed on key #%d (%s): %s", idx + 1, model, exc)
                    last_error = exc

        raise RuntimeError(f"All Gemini fallback tiers failed: {last_error or 'all keys in cooldown'}")


_gateway_singleton: GroqGateway | None = None


def get_groq_gateway() -> GroqGateway:
    """Return shared GroqGateway instance so telemetry persists across requests."""
    global _gateway_singleton
    if _gateway_singleton is None:
        _gateway_singleton = GroqGateway()
    return _gateway_singleton
