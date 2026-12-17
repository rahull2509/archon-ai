"""Provider-agnostic LLM abstraction, multi-provider adapters, cassette replay, and model router."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from archon_ai.schemas import TaskClass

T = TypeVar("T", bound=BaseModel)


class LLMProviderError(RuntimeError):
    """Typed provider failure (timeout, HTTP error, invalid structured output)."""

    def __init__(self, message: str, *, code: str = "LLM_PROVIDER_ERROR", retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class LLMMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass(frozen=True)
class LLMResult:
    provider: str
    model: str
    text: str
    parsed: dict[str, Any] | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0


class LLMProvider(Protocol):
    name: str

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        response_schema: type[BaseModel] | None = None,
        max_tokens: int = 2048,
        timeout_s: float = 30.0,
    ) -> LLMResult: ...


class DeterministicRuleProvider:
    """Zero-network deterministic provider used when no external LLM API key is configured or in tests.

    Never fabricates geometry or fake LLM claims; returns explicit deterministic routing metadata so
    downstream agents run pure rule-based extraction and OR-Tools CP-SAT optimization transparently.
    """

    name = "deterministic"

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        model: str = "archon-deterministic-v1",
        response_schema: type[BaseModel] | None = None,
        max_tokens: int = 2048,
        timeout_s: float = 30.0,
    ) -> LLMResult:
        _ = (response_schema, max_tokens, timeout_s)
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        return LLMResult(
            provider=self.name,
            model=model,
            text=last_user,
            parsed=None,
            prompt_tokens=max(1, len(last_user) // 4),
            completion_tokens=0,
            cost_usd=0.0,
        )


class CassetteReplayProvider:
    """Replays pre-recorded structured LLM responses by exact key/substring for deterministic E3/E4 evals."""

    name = "cassette_replay"

    def __init__(self, responses: dict[str, dict[str, Any] | str]) -> None:
        self._responses = responses

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        model: str = "cassette-v1",
        response_schema: type[BaseModel] | None = None,
        max_tokens: int = 2048,
        timeout_s: float = 30.0,
    ) -> LLMResult:
        _ = (max_tokens, timeout_s)
        user_text = "\n".join(m.content for m in messages if m.role == "user")
        matched: dict[str, Any] | str | None = None
        for key, value in self._responses.items():
            if key in user_text:
                matched = value
                break
        if matched is None:
            raise LLMProviderError("No matching cassette entry found.", code="CASSETTE_MISS")

        if isinstance(matched, dict):
            if response_schema is not None:
                try:
                    response_schema.model_validate(matched)
                except ValidationError as exc:
                    raise LLMProviderError(f"Cassette schema mismatch: {exc}", code="INVALID_SCHEMA") from exc
            return LLMResult(
                provider=self.name,
                model=model,
                text=json.dumps(matched),
                parsed=matched,
                prompt_tokens=64,
                completion_tokens=64,
            )
        return LLMResult(
            provider=self.name,
            model=model,
            text=matched,
            parsed=None,
            prompt_tokens=64,
            completion_tokens=32,
        )


class OpenAICompatibleProvider:
    """Adapter for OpenAI / Azure OpenAI / vLLM / Ollama chat-completions endpoints."""

    name = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._client = http_client

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        model: str = "gpt-4o-mini",
        response_schema: type[BaseModel] | None = None,
        max_tokens: int = 2048,
        timeout_s: float = 30.0,
    ) -> LLMResult:
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": max_tokens,
            "temperature": 0.1,
        }
        if response_schema is not None:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        try:
            if self._client is not None:
                resp = await self._client.post(
                    f"{self._base_url}/chat/completions", json=payload, headers=headers, timeout=timeout_s
                )
            else:
                async with httpx.AsyncClient(timeout=timeout_s) as client:
                    resp = await client.post(
                        f"{self._base_url}/chat/completions", json=payload, headers=headers
                    )
        except httpx.TimeoutException as exc:
            raise LLMProviderError("LLM request timed out.", code="LLM_TIMEOUT", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise LLMProviderError(
                f"LLM transport error: {exc}", code="LLM_HTTP_ERROR", retryable=True
            ) from exc

        if resp.status_code >= 400:
            raise LLMProviderError(
                f"Provider returned HTTP {resp.status_code}",
                code="LLM_UPSTREAM_ERROR",
                retryable=resp.status_code >= 500 or resp.status_code == 429,
            )

        body = resp.json()
        text = str(body["choices"][0]["message"]["content"])
        usage = body.get("usage") or {}
        parsed = _validate_structured_json(text, response_schema)
        return LLMResult(
            provider=self.name,
            model=model,
            text=text,
            parsed=parsed,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            cost_usd=0.0,
        )


class GeminiProvider:
    """Adapter for Google Gemini REST generateContent API."""

    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._client = http_client

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        model: str = "gemini-2.0-flash",
        response_schema: type[BaseModel] | None = None,
        max_tokens: int = 2048,
        timeout_s: float = 30.0,
    ) -> LLMResult:
        system_parts = [m.content for m in messages if m.role == "system"]
        contents = [
            {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
            for m in messages
            if m.role != "system"
        ]
        gen_cfg: dict[str, Any] = {"maxOutputTokens": max_tokens, "temperature": 0.1}
        if response_schema is not None:
            gen_cfg["responseMimeType"] = "application/json"

        payload: dict[str, Any] = {"contents": contents, "generationConfig": gen_cfg}
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n".join(system_parts)}]}

        url = f"{self._base_url}/models/{model}:generateContent"
        headers = {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}
        try:
            if self._client is not None:
                resp = await self._client.post(url, json=payload, headers=headers, timeout=timeout_s)
            else:
                async with httpx.AsyncClient(timeout=timeout_s) as client:
                    resp = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise LLMProviderError("Gemini request timed out.", code="LLM_TIMEOUT", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise LLMProviderError(
                f"Gemini transport error: {exc}", code="LLM_HTTP_ERROR", retryable=True
            ) from exc

        if resp.status_code >= 400:
            raise LLMProviderError(
                f"Gemini returned HTTP {resp.status_code}",
                code="LLM_UPSTREAM_ERROR",
                retryable=resp.status_code >= 500 or resp.status_code == 429,
            )

        body = resp.json()
        text = str(body["candidates"][0]["content"]["parts"][0]["text"])
        usage = body.get("usageMetadata") or {}
        parsed = _validate_structured_json(text, response_schema)
        return LLMResult(
            provider=self.name,
            model=model,
            text=text,
            parsed=parsed,
            prompt_tokens=int(usage.get("promptTokenCount", 0)),
            completion_tokens=int(usage.get("candidatesTokenCount", 0)),
            cost_usd=0.0,
        )


def _validate_structured_json(
    text: str,
    response_schema: type[BaseModel] | None,
) -> dict[str, Any] | None:
    if response_schema is None:
        return None
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        raw = json.loads(stripped)
        validated = response_schema.model_validate(raw)
        return validated.model_dump(mode="json")
    except (json.JSONDecodeError, ValidationError) as exc:
        raise LLMProviderError(
            f"Structured output validation failed: {exc}", code="LLM_SCHEMA_INVALID"
        ) from exc


@dataclass
class ModelRoute:
    provider_name: str
    model_name: str


@dataclass
class ModelRouter:
    """Routes AI tasks to configured providers with deterministic fallback and allow-list enforcement."""

    providers: dict[str, LLMProvider] = field(default_factory=dict)
    routes: dict[TaskClass, ModelRoute] = field(default_factory=dict)
    fallback_provider: str = "deterministic"

    @classmethod
    def from_environment(cls) -> ModelRouter:
        providers: dict[str, LLMProvider] = {"deterministic": DeterministicRuleProvider()}
        default_provider = "deterministic"
        default_model = "archon-deterministic-v1"

        gemini_key = os.getenv("ARCHON_GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")
        openai_key = os.getenv("ARCHON_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")

        if gemini_key:
            providers["gemini"] = GeminiProvider(api_key=gemini_key)
            default_provider = "gemini"
            default_model = os.getenv("ARCHON_GEMINI_MODEL", "gemini-2.0-flash")
        elif openai_key:
            providers["openai"] = OpenAICompatibleProvider(
                api_key=openai_key,
                base_url=os.getenv("ARCHON_OPENAI_BASE_URL", "https://api.openai.com/v1"),
            )
            default_provider = "openai"
            default_model = os.getenv("ARCHON_OPENAI_MODEL", "gpt-4o-mini")

        routes: dict[TaskClass, ModelRoute] = {
            "classify": ModelRoute(default_provider, default_model),
            "extract": ModelRoute(default_provider, default_model),
            "plan": ModelRoute(default_provider, default_model),
            "reason": ModelRoute(default_provider, default_model),
            "vision": ModelRoute(default_provider, default_model),
        }
        return cls(providers=providers, routes=routes)

    async def call(
        self,
        task: TaskClass,
        messages: list[LLMMessage],
        *,
        response_schema: type[BaseModel] | None = None,
        allowed_providers: frozenset[str] | None = None,
        timeout_s: float = 25.0,
    ) -> LLMResult:
        route = self.routes.get(task, ModelRoute(self.fallback_provider, "archon-deterministic-v1"))
        provider_name = route.provider_name
        model_name = route.model_name
        if allowed_providers is not None and provider_name not in allowed_providers:
            provider_name = self.fallback_provider
            model_name = "archon-deterministic-v1"

        provider = self.providers.get(provider_name) or self.providers[self.fallback_provider]
        try:
            return await provider.generate(
                messages,
                model=model_name,
                response_schema=response_schema,
                timeout_s=timeout_s,
            )
        except LLMProviderError:
            if provider_name != self.fallback_provider and self.fallback_provider in self.providers:
                fb = self.providers[self.fallback_provider]
                return await fb.generate(
                    messages,
                    model="archon-deterministic-v1",
                    response_schema=response_schema,
                    timeout_s=timeout_s,
                )
            raise
