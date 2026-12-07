"""Gemini API client wrapper using google-genai with structured JSON parsing."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any, Dict, Optional, Tuple, Type, TypeVar

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings, is_valid_gemini_api_key

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

_API_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z\-_]{10,}")


class GeminiNotConfiguredError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing or still set to placeholder."""


class GeminiServiceError(RuntimeError):
    """Raised when Gemini API fails or returns unrecoverable output."""

    def __init__(self, message: str, http_status: int = 502) -> None:
        super().__init__(message)
        self.http_status = http_status


def _strip_json_fences(raw_text: str) -> str:
    """Strip markdown code fences if present around JSON output."""
    text = (raw_text or "").strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return text


def _sanitize_error_text(text: str, api_key: str = "") -> str:
    """Redact API keys or credential tokens before logging or returning errors."""
    cleaned = text or ""
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    cleaned = _API_KEY_PATTERN.sub("[REDACTED_KEY]", cleaned)
    cleaned = re.sub(r"([?&]key=)[^&\s]+", r"\1[REDACTED]", cleaned, flags=re.IGNORECASE)
    return cleaned


class GeminiClient:
    """Thread-safe async wrapper around google.genai.Client."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> None:
        self._explicit_api_key = api_key
        self._explicit_model = model
        self._explicit_timeout = timeout_seconds
        self._client: Optional[genai.Client] = None
        self._client_key: Optional[str] = None
        self._client_timeout: Optional[float] = None
        self._verify_cache: Optional[Tuple[str, str, float, Dict[str, Any]]] = None

    @property
    def api_key(self) -> str:
        if self._explicit_api_key is not None:
            return self._explicit_api_key.strip()
        return (get_settings().gemini_api_key or "").strip()

    @property
    def model(self) -> str:
        if self._explicit_model is not None:
            return self._explicit_model
        return get_settings().gemini_model

    @property
    def timeout_seconds(self) -> float:
        if self._explicit_timeout is not None:
            return self._explicit_timeout
        return get_settings().gemini_timeout_seconds

    @property
    def is_configured(self) -> bool:
        return is_valid_gemini_api_key(self.api_key)

    async def verify_connection(
        self,
        force_refresh: bool = False,
        cache_ttl_seconds: float = 30.0,
    ) -> Dict[str, Any]:
        """Verify Gemini API key and model accessibility without exposing credentials."""
        key = self.api_key
        model_name = self.model
        if not is_valid_gemini_api_key(key):
            return {
                "status": "key_missing",
                "connected": False,
                "configured": False,
                "model": model_name,
                "error": "GEMINI_API_KEY is not configured. Set a valid key in backend/.env.",
            }

        now = time.monotonic()
        if (
            not force_refresh
            and self._verify_cache is not None
            and self._verify_cache[0] == key
            and self._verify_cache[1] == model_name
            and (now - self._verify_cache[2]) < cache_ttl_seconds
        ):
            return dict(self._verify_cache[3])

        client = self._get_client()
        timeout = min(self.timeout_seconds, 10.0)
        try:
            await asyncio.wait_for(
                asyncio.to_thread(lambda: client.models.get(model=model_name)),
                timeout=timeout + 1.0,
            )
            result: Dict[str, Any] = {
                "status": "connected",
                "connected": True,
                "configured": True,
                "model": model_name,
                "error": None,
            }
        except Exception as exc:
            translated = self._classify_exception(exc)
            logger.warning("Gemini health verification failed: %s", translated)
            result = {
                "status": "connection_error",
                "connected": False,
                "configured": True,
                "model": model_name,
                "error": str(translated),
            }

        self._verify_cache = (key, model_name, now, result)
        return dict(result)

    def _get_client(self) -> genai.Client:
        key = self.api_key
        if not is_valid_gemini_api_key(key):
            raise GeminiNotConfiguredError(
                "GEMINI_API_KEY is not configured. Set a valid GEMINI_API_KEY in backend/.env."
            )
        timeout = self.timeout_seconds
        if self._client is not None and (
            self._client_key is None or (self._client_key == key and self._client_timeout == timeout)
        ):
            return self._client
        http_options = types.HttpOptions(timeout=max(1000, int(timeout * 1000)))
        self._client = genai.Client(api_key=key, http_options=http_options)
        self._client_key = key
        self._client_timeout = timeout
        return self._client

    def _classify_exception(self, exc: Exception) -> GeminiServiceError:
        """Translate upstream SDK, network, and timeout failures into safe errors."""
        key = self.api_key
        if isinstance(exc, (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException)):
            return GeminiServiceError(
                f"Gemini API request timed out after {self.timeout_seconds:.0f}s.",
                http_status=504,
            )

        if isinstance(exc, genai_errors.APIError):
            code = getattr(exc, "code", None) or 0
            detail = _sanitize_error_text(
                f"{getattr(exc, 'status', '')} {getattr(exc, 'message', '') or str(exc)}",
                api_key=key,
            ).lower()

            if code in {401, 403} or "api_key_invalid" in detail or "api key not valid" in detail:
                return GeminiServiceError(
                    "Gemini API authentication failed: GEMINI_API_KEY is invalid or unauthorized.",
                    http_status=502,
                )
            if code == 400 and ("api key" in detail or "api_key" in detail):
                return GeminiServiceError(
                    "Gemini API authentication failed: GEMINI_API_KEY is invalid.",
                    http_status=502,
                )
            if code == 429 or "quota" in detail or "resource_exhausted" in detail or "rate limit" in detail:
                return GeminiServiceError(
                    "Gemini API quota or rate limit exceeded. Please verify billing/quota or retry later.",
                    http_status=429,
                )
            if code == 404 or "not found" in detail or "not supported for generatecontent" in detail:
                return GeminiServiceError(
                    f"Gemini model '{self.model}' is unavailable or unsupported for this API key.",
                    http_status=503,
                )
            if code in {408, 504}:
                return GeminiServiceError(
                    f"Gemini API request timed out (HTTP {code}).",
                    http_status=504,
                )
            if code >= 500:
                return GeminiServiceError(
                    f"Gemini API service is temporarily unavailable (HTTP {code}).",
                    http_status=503,
                )
            safe_msg = _sanitize_error_text(str(exc), api_key=key)
            return GeminiServiceError(f"Gemini API error (HTTP {code}): {safe_msg}", http_status=502)

        if isinstance(exc, (httpx.RequestError, OSError)):
            safe_msg = _sanitize_error_text(str(exc), api_key=key)
            return GeminiServiceError(
                f"Network error while contacting Gemini API: {safe_msg}",
                http_status=503,
            )

        safe_msg = _sanitize_error_text(str(exc), api_key=key)
        return GeminiServiceError(f"Gemini API request failed: {safe_msg}", http_status=502)

    async def generate_json(
        self,
        prompt: str,
        schema: Type[T],
        system_instruction: Optional[str] = None,
        temperature: float = 0.1,
    ) -> T:
        """Call Gemini and validate structured JSON output with a Pydantic model."""
        client = self._get_client()
        model_name = self.model
        timeout = self.timeout_seconds

        def _call() -> str:
            config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=temperature,
                response_mime_type="application/json",
                response_schema=schema,
            )
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config,
            )
            return response.text or ""

        try:
            raw_text = await asyncio.wait_for(asyncio.to_thread(_call), timeout=timeout + 2.0)
        except GeminiNotConfiguredError:
            raise
        except Exception as exc:
            translated = self._classify_exception(exc)
            logger.warning("Gemini JSON generation failed: %s", translated)
            raise translated from exc

        cleaned = _strip_json_fences(raw_text)
        if not cleaned:
            raise GeminiServiceError("Gemini returned an empty JSON response.", http_status=502)

        try:
            payload: Any = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            logger.warning("Malformed JSON from Gemini: %s", cleaned[:300])
            raise GeminiServiceError(f"Gemini returned malformed JSON: {exc}", http_status=502) from exc

        try:
            return schema.model_validate(payload)
        except ValidationError as exc:
            logger.warning("Gemini JSON failed Pydantic validation: %s", exc)
            raise GeminiServiceError(
                f"Gemini output failed schema validation: {exc}",
                http_status=502,
            ) from exc

    async def generate_text(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.3,
    ) -> str:
        """Generate grounded natural language text using Gemini."""
        client = self._get_client()
        model_name = self.model
        timeout = self.timeout_seconds

        def _call() -> str:
            config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=temperature,
            )
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config,
            )
            return (response.text or "").strip()

        try:
            text = await asyncio.wait_for(asyncio.to_thread(_call), timeout=timeout + 2.0)
        except GeminiNotConfiguredError:
            raise
        except Exception as exc:
            translated = self._classify_exception(exc)
            logger.warning("Gemini text generation failed: %s", translated)
            raise translated from exc

        if not text:
            raise GeminiServiceError("Gemini returned an empty text response.", http_status=502)
        return text


gemini_client = GeminiClient()
