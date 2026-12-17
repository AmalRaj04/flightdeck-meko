"""Minimal OpenAI-compatible JSON client with usage capture (Phase 0).

One code path for Gemini, Groq, Ollama and vLLM (ADR-11). The JSON step protocol
is plain JSON validated by Pydantic, not native function-calling (ADR-03).

Phase 2 adds the response cache and the step-protocol rules on top of this.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, TypeVar

from openai import OpenAI
from pydantic import BaseModel, ValidationError

from flightdeck.config import ModelCfg, Settings
from flightdeck.telemetry import CallRecord, JsonlWriter, utc_now_iso

T = TypeVar("T", bound=BaseModel)
Message = dict[str, str]


class Usage(BaseModel):
    prompt_tokens: int
    cached_prompt_tokens: int | None  # None = the provider did not report it
    uncached_prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    model: str


class LLMOutputError(RuntimeError):
    """The model did not return valid JSON for the schema, even after one retry."""


class LLMUsageMissingError(RuntimeError):
    """The provider returned no token usage. Every call must be measurable (ARD §1)."""


def parse_usage(response: Any, latency_ms: float, fallback_model: str) -> Usage:
    """Read token usage from an OpenAI-style response, including cached prompt tokens if any."""
    usage = getattr(response, "usage", None)
    if usage is None or getattr(usage, "prompt_tokens", None) is None:
        raise LLMUsageMissingError("response has no usage block")
    prompt = int(usage.prompt_tokens)
    completion = int(getattr(usage, "completion_tokens", 0) or 0)
    details = getattr(usage, "prompt_tokens_details", None)
    cached_raw = getattr(details, "cached_tokens", None) if details is not None else None
    cached = int(cached_raw) if cached_raw is not None else None
    return Usage(
        prompt_tokens=prompt,
        cached_prompt_tokens=cached,
        uncached_prompt_tokens=prompt - (cached or 0),
        completion_tokens=completion,
        latency_ms=latency_ms,
        model=str(getattr(response, "model", None) or fallback_model),
    )


def schema_instruction(schema: type[BaseModel]) -> str:
    return (
        "Respond with a single JSON object only (no prose, no code fences) "
        "that validates against this JSON Schema:\n"
        + json.dumps(schema.model_json_schema(), separators=(",", ":"))
    )


def with_schema(messages: list[Message], schema: type[BaseModel]) -> list[Message]:
    """Append the schema instruction to the system message (or add one)."""
    instruction = schema_instruction(schema)
    out = [dict(m) for m in messages]
    if out and out[0].get("role") == "system":
        out[0]["content"] = out[0]["content"].rstrip() + "\n\n" + instruction
    else:
        out.insert(0, {"role": "system", "content": instruction})
    return out


class LLMClient:
    """`complete_json` = one validated JSON answer + its usage; every attempt is logged."""

    def __init__(
        self,
        *,
        model: str,
        log_path: Path | str,
        model_cfg: ModelCfg | None = None,
        openai_client: Any = None,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout_s: float = 60.0,
    ) -> None:
        self.model = model
        self.model_cfg = model_cfg or ModelCfg()
        self.log = JsonlWriter(log_path)
        self._client: Any = openai_client or OpenAI(
            base_url=base_url, api_key=api_key, timeout=timeout_s, max_retries=3
        )

    @classmethod
    def from_settings(
        cls, settings: Settings, *, log_path: Path | str, model_cfg: ModelCfg | None = None
    ) -> LLMClient:
        if not settings.llm_ready:
            raise RuntimeError("LLM_BASE_URL, LLM_API_KEY and LLM_MODEL must be set in .env")
        return cls(
            model=settings.llm_model,
            log_path=log_path,
            model_cfg=model_cfg,
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            timeout_s=settings.llm_timeout_s,
        )

    def complete_json(
        self,
        messages: list[Message],
        schema: type[T],
        *,
        agent: str,
        step: int,
        ticket_id: str | None = None,
    ) -> tuple[T, Usage]:
        convo = with_schema(messages, schema)
        last_error = ""
        for attempt in range(2):  # first try + one retry
            is_retry = attempt == 1
            content, usage = self._call(convo)
            try:
                parsed = schema.model_validate(json.loads(content))
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                self._log(usage, agent, step, ticket_id, retry=is_retry, ok=False, error=last_error)
                convo = [
                    *convo,
                    {"role": "assistant", "content": content},
                    {
                        "role": "user",
                        "content": "Your reply was not valid for the schema. Error:\n"
                        + last_error[:1500]
                        + "\nReply again with only the corrected JSON object.",
                    },
                ]
                continue
            self._log(usage, agent, step, ticket_id, retry=is_retry, ok=True, error=None)
            return parsed, usage
        raise LLMOutputError(last_error)

    def _call(self, messages: list[Message]) -> tuple[str, Usage]:
        start = time.perf_counter()
        response = self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.model_cfg.temperature,
            max_tokens=self.model_cfg.max_tokens,
            response_format={"type": "json_object"},
        )
        latency_ms = (time.perf_counter() - start) * 1000
        usage = parse_usage(response, latency_ms, self.model)
        content = response.choices[0].message.content or ""
        return content, usage

    def _log(
        self,
        usage: Usage,
        agent: str,
        step: int,
        ticket_id: str | None,
        *,
        retry: bool,
        ok: bool,
        error: str | None,
    ) -> None:
        self.log.write(
            CallRecord(
                ts=utc_now_iso(),
                ticket_id=ticket_id,
                agent=agent,
                step=step,
                prompt_tokens=usage.prompt_tokens,
                cached_prompt_tokens=usage.cached_prompt_tokens,
                uncached_prompt_tokens=usage.uncached_prompt_tokens,
                completion_tokens=usage.completion_tokens,
                latency_ms=round(usage.latency_ms, 1),
                model=usage.model,
                retry=retry,
                ok=ok,
                error=error,
            )
        )
