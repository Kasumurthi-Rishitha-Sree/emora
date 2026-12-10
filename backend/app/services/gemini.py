"""The single place where EMORA talks to Google Gemini.

Every feature that needs Gemini (journal analysis, companion chat, insight
summaries) goes through GeminiService so the client, model name, timeouts,
retries and error mapping live in one place. The API key never leaves the backend."""

import json
import logging
import time
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

log = logging.getLogger("emora.gemini")

T = TypeVar("T", bound=BaseModel)


class GeminiError(Exception):
    """code: not_configured | timeout | rate_limited | upstream_error | invalid_output | blocked | auth_error"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class _Client(Protocol):
    def generate(self, *, system: str, contents: list[dict], json_schema: type[BaseModel] | None,
                 temperature: float, model: str | None = None, thinking: str | None = None) -> str: ...


class GoogleGenAIClient:
    """Adapter over the official google-genai SDK."""

    def __init__(self, api_key: str, model: str, timeout_seconds: float, base_url: str | None = None):
        from google import genai
        from google.genai import types

        self._types = types
        self._model = model
        opts: dict[str, Any] = {"timeout": int(timeout_seconds * 1000)}
        if base_url:
            opts["base_url"] = base_url
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(**opts))

    _thinking_unsupported: set[str] = set()

    def _config(self, system, json_schema, temperature, model, thinking):
        types = self._types
        cfg: dict[str, Any] = {"system_instruction": system, "temperature": temperature}
        if json_schema is not None:
            cfg["response_mime_type"] = "application/json"
            cfg["response_schema"] = json_schema
        if thinking and model not in self._thinking_unsupported:
            # less internal "thinking" = much faster replies; fine for conversation
            cfg["thinking_config"] = types.ThinkingConfig(thinking_level=thinking.upper())
        return types.GenerateContentConfig(**cfg)

    def _contents(self, contents):
        types = self._types
        return [types.Content(role="model" if c["role"] == "assistant" else "user", parts=[types.Part(text=c["text"])])
                for c in contents]

    def _with_thinking_fallback(self, fn, model, thinking):
        try:
            return fn(thinking)
        except Exception as exc:  # noqa: BLE001
            if thinking and getattr(exc, "code", None) == 400 and "think" in str(exc).lower():
                log.info("model %s does not accept thinking_level; retrying without it", model)
                self._thinking_unsupported.add(model)
                return fn(None)
            raise

    def stream(self, *, system: str, contents: list[dict], temperature: float, model: str | None = None,
               thinking: str | None = None):
        m = model or self._model
        th = thinking if m not in self._thinking_unsupported else None
        started = False
        try:
            for chunk in self._client.models.generate_content_stream(
                    model=m, contents=self._contents(contents), config=self._config(system, None, temperature, m, th)):
                text = getattr(chunk, "text", None)
                if text:
                    started = True
                    yield text
        except Exception as exc:  # noqa: BLE001
            # the request is only sent when iterating, so the thinking fallback lives here
            if th and not started and getattr(exc, "code", None) == 400 and "think" in str(exc).lower():
                log.info("model %s does not accept thinking_level; retrying without it", m)
                self._thinking_unsupported.add(m)
                yield from self.stream(system=system, contents=contents, temperature=temperature, model=m)
                return
            raise

    def generate(self, *, system: str, contents: list[dict], json_schema: type[BaseModel] | None,
                 temperature: float, model: str | None = None, thinking: str | None = None) -> str:
        m = model or self._model
        resp = self._with_thinking_fallback(
            lambda th: self._client.models.generate_content(
                model=m, contents=self._contents(contents), config=self._config(system, json_schema, temperature, m, th)),
            m, thinking)
        text = getattr(resp, "text", None)
        if not text:
            reason = None
            try:
                reason = resp.prompt_feedback.block_reason  # type: ignore[union-attr]
            except AttributeError:
                pass
            if reason:
                raise GeminiError("blocked", "Gemini declined to respond to this content.")
            raise GeminiError("upstream_error", "Gemini returned an empty response.")
        return text


def _map_exception(exc: Exception) -> GeminiError:
    if isinstance(exc, GeminiError):
        return exc
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return GeminiError("timeout", "Gemini did not respond in time.")
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        if code == 429:
            if "quota" in str(exc).lower():  # daily / plan quota used up: retrying the same model is pointless
                return GeminiError("quota_exceeded", "The Gemini usage limit for this model has been reached.")
            return GeminiError("rate_limited", "Gemini rate limit reached. Please try again shortly.")
        if code in (401, 403):
            return GeminiError("auth_error", "Gemini rejected the API key. Check GEMINI_API_KEY.")
        if code == 404:
            return GeminiError("upstream_error", "Configured Gemini model was not found. Check GEMINI_MODEL.")
        if code >= 500:
            return GeminiError("upstream_error", "Gemini is busy or temporarily unavailable. Please try again shortly.")
    if "connect" in name or "network" in name:
        return GeminiError("upstream_error", "Could not reach Gemini.")
    return GeminiError("upstream_error", "Gemini request failed.")


_TRANSIENT = {"timeout", "rate_limited", "upstream_error"}
_TRY_ANOTHER_MODEL = _TRANSIENT | {"quota_exceeded"}  # worth trying a different model, not the same one again


class GeminiService:
    """Calls the primary model; if it is overloaded / unavailable (after one retry), tries the
    fallback models in order. Every result reports which model actually answered."""

    def __init__(self, client: _Client | None, model: str, fallbacks: list[str] | None = None):
        self._client = client
        self.model = model
        self.fallbacks = [m for m in (fallbacks or []) if m and m != model]

    @property
    def configured(self) -> bool:
        return self._client is not None

    def _call_one(self, model: str, retries: int, **kwargs) -> str:
        last: GeminiError | None = None
        for attempt in range(retries + 1):
            try:
                return self._client.generate(model=model, **kwargs)  # type: ignore[union-attr]
            except Exception as exc:  # noqa: BLE001 - mapped below
                last = _map_exception(exc)
                log.warning("gemini call failed model=%s attempt=%d code=%s", model, attempt + 1, last.code)
                if last.code not in _TRANSIENT or last.code == "timeout" or attempt == retries:
                    break
                time.sleep(1.0 if last.code != "rate_limited" else 2.0)
        assert last is not None
        raise last

    def _call(self, **kwargs) -> tuple[str, str]:
        if self._client is None:
            raise GeminiError("not_configured", "AI features are not configured (GEMINI_API_KEY missing).")
        models = [self.model, *self.fallbacks]
        last: GeminiError | None = None
        for i, m in enumerate(models):
            try:
                return self._call_one(m, 1 if i == 0 else 0, **kwargs), m
            except GeminiError as exc:
                last = exc
                # only move on for capacity / availability problems or a missing model, never for bad keys or content
                missing_model = exc.code == "upstream_error" and "not found" in exc.message.lower()
                if exc.code not in _TRY_ANOTHER_MODEL and not missing_model:
                    raise
                if i + 1 < len(models):
                    log.warning("gemini model %s unavailable (%s); trying %s", m, exc.code, models[i + 1])
        assert last is not None
        raise last

    def generate_text(self, *, system: str, contents: list[dict], temperature: float = 0.8,
                      return_model: bool = False, thinking: str | None = None):
        kw = {"thinking": thinking} if thinking else {}
        text, used = self._call(system=system, contents=contents, json_schema=None, temperature=temperature, **kw)
        return (text.strip(), used) if return_model else text.strip()

    def stream_text(self, *, system: str, contents: list[dict], temperature: float = 0.8,
                    thinking: str | None = None):
        """Yields ("model", name) once, then ("delta", text) chunks. Falls back to other models only
        before the first chunk arrives (never mixes two models in one reply)."""
        if self._client is None:
            raise GeminiError("not_configured", "AI features are not configured (GEMINI_API_KEY missing).")
        if not hasattr(self._client, "stream"):
            text, used = self._call(system=system, contents=contents, json_schema=None, temperature=temperature)
            yield ("model", used)
            yield ("delta", text)
            return
        models = [self.model, *self.fallbacks]
        last: GeminiError | None = None
        for i, m in enumerate(models):
            for attempt in range(2 if i == 0 else 1):
                started = False
                try:
                    for piece in self._client.stream(system=system, contents=contents, temperature=temperature,
                                                     model=m, thinking=thinking):
                        if not started:
                            started = True
                            yield ("model", m)
                        yield ("delta", piece)
                    if not started:
                        raise GeminiError("upstream_error", "Gemini returned an empty response.")
                    return
                except Exception as exc:  # noqa: BLE001
                    err = _map_exception(exc)
                    if started:  # cut off mid-reply: report, do not switch model
                        raise err
                    last = err
                    log.warning("gemini stream failed model=%s attempt=%d code=%s", m, attempt + 1, err.code)
                    missing_model = err.code == "upstream_error" and "not found" in err.message.lower()
                    if err.code not in _TRY_ANOTHER_MODEL and not missing_model:
                        raise err
                    if missing_model or err.code in ("quota_exceeded", "timeout"):
                        break  # a slow or exhausted model: go straight to the next one
                    if attempt == 0 and i == 0:
                        time.sleep(0.5)
        assert last is not None
        raise last

    def generate_json(self, *, system: str, prompt: str, schema: type[T], temperature: float = 0.3,
                      validate: type[T] | None = None, return_model: bool = False):
        """Ask for JSON matching `schema`; validate against `validate` (defaults to schema).
        Invalid output is retried once, then raised as invalid_output."""
        target = validate or schema
        for attempt in range(2):
            raw, used = self._call(system=system, contents=[{"role": "user", "text": prompt}], json_schema=schema,
                                   temperature=temperature)
            try:
                value = target.model_validate(json.loads(_strip_fences(raw)))
                return (value, used) if return_model else value
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                log.warning("gemini invalid json attempt=%d (%s)", attempt + 1, type(exc).__name__)
        raise GeminiError("invalid_output", "The AI returned a response that could not be validated.")


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        if t.endswith("```"):
            t = t[:-3]
    return t.strip()


_service: GeminiService | None = None


def get_gemini_service() -> GeminiService:
    global _service
    if _service is None:
        s = get_settings()
        client = (GoogleGenAIClient(s.gemini_api_key, s.gemini_model, s.gemini_timeout_seconds, s.gemini_base_url)
                  if s.gemini_api_key else None)
        fallbacks = [m.strip() for m in (s.gemini_fallback_models or "").split(",") if m.strip()]
        _service = GeminiService(client, s.gemini_model, fallbacks)
    return _service


_chat_service: GeminiService | None = None


def get_chat_gemini_service() -> GeminiService:
    """The companion chat uses its own (fast) model; journal analysis keeps the main model."""
    global _chat_service
    if _chat_service is None:
        s = get_settings()
        model = s.gemini_chat_model or s.gemini_model
        client = (GoogleGenAIClient(s.gemini_api_key, model, s.gemini_chat_timeout_seconds, s.gemini_base_url)
                  if s.gemini_api_key else None)
        fallbacks = [m.strip() for m in (s.gemini_chat_fallback_models or "").split(",") if m.strip()]
        _chat_service = GeminiService(client, model, fallbacks)
    return _chat_service


def gemini_http_error(exc: GeminiError):
    """Map to an API error with an honest, user-facing message."""
    from app.core.errors import APIError

    status = {"not_configured": 503, "timeout": 504, "rate_limited": 429, "quota_exceeded": 429, "auth_error": 503,
              "invalid_output": 502, "blocked": 422}.get(exc.code, 502)
    return APIError(status, f"ai_{exc.code}", exc.message)
