from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import BaseModel

from flightdeck.llm.client import (
    LLMClient,
    LLMOutputError,
    LLMUsageMissingError,
    parse_usage,
    with_schema,
)


class Answer(BaseModel):
    status: str
    hub_closed: bool


def _response(
    content: str, prompt: int = 100, completion: int = 10, cached: int | None = None
) -> Any:
    details = SimpleNamespace(cached_tokens=cached) if cached is not None else None
    usage = SimpleNamespace(
        prompt_tokens=prompt, completion_tokens=completion, prompt_tokens_details=details
    )
    message = SimpleNamespace(content=content)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message)], usage=usage, model="fake-model"
    )


class FakeOpenAI:
    def __init__(self, responses: list[Any]) -> None:
        self.responses = list(responses)
        self.requests: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> Any:
        self.requests.append(kwargs)
        return self.responses.pop(0)


def _client(fake: FakeOpenAI, tmp_path: Path) -> LLMClient:
    return LLMClient(model="fake-model", log_path=tmp_path / "calls.jsonl", openai_client=fake)


def _lines(tmp_path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]


def test_parse_usage_with_cached_tokens() -> None:
    u = parse_usage(_response("{}", prompt=1000, completion=50, cached=600), 12.0, "m")
    assert (u.prompt_tokens, u.cached_prompt_tokens, u.uncached_prompt_tokens) == (1000, 600, 400)
    assert u.completion_tokens == 50


def test_parse_usage_without_cached_tokens_reports_none() -> None:
    u = parse_usage(_response("{}", prompt=300), 1.0, "m")
    assert u.cached_prompt_tokens is None
    assert u.uncached_prompt_tokens == 300


def test_parse_usage_missing_raises() -> None:
    with pytest.raises(LLMUsageMissingError):
        parse_usage(SimpleNamespace(usage=None), 1.0, "m")


def test_schema_goes_into_system_message() -> None:
    msgs = with_schema(
        [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "hi"}], Answer
    )
    assert len(msgs) == 2
    assert msgs[0]["content"].startswith("Be brief.")
    assert '"hub_closed"' in msgs[0]["content"]


def test_valid_json_is_parsed_and_logged(tmp_path: Path) -> None:
    fake = FakeOpenAI([_response('{"status": "closed", "hub_closed": true}', cached=40)])
    out, usage = _client(fake, tmp_path).complete_json(
        [{"role": "user", "content": "x"}], Answer, agent="M.fl1", step=1, ticket_id="T-0001"
    )
    assert out == Answer(status="closed", hub_closed=True)
    assert usage.cached_prompt_tokens == 40
    req = fake.requests[0]
    assert req["temperature"] == 0 and req["response_format"] == {"type": "json_object"}
    (line,) = _lines(tmp_path)
    assert line["ticket_id"] == "T-0001" and line["agent"] == "M.fl1" and line["ok"] is True
    assert line["retry"] is False
    assert line["prompt_tokens"] == 100 and line["uncached_prompt_tokens"] == 60
    expected_keys = {
        "ts",
        "ticket_id",
        "agent",
        "step",
        "prompt_tokens",
        "cached_prompt_tokens",
        "uncached_prompt_tokens",
        "completion_tokens",
        "latency_ms",
        "model",
        "cache_hit",
        "retry",
        "ok",
        "error",
    }
    assert set(line) == expected_keys


def test_one_retry_then_success_counts_both_calls(tmp_path: Path) -> None:
    fake = FakeOpenAI([_response("not json"), _response('{"status": "ok", "hub_closed": false}')])
    out, _ = _client(fake, tmp_path).complete_json(
        [{"role": "user", "content": "x"}], Answer, agent="a", step=1
    )
    assert out.status == "ok"
    first, second = _lines(tmp_path)
    assert first["ok"] is False and first["retry"] is False and first["error"]
    assert second["ok"] is True and second["retry"] is True
    # the retry carries the bad answer and the validation error
    assert fake.requests[1]["messages"][-2]["content"] == "not json"
    assert "not valid" in fake.requests[1]["messages"][-1]["content"]


def test_two_invalid_answers_raise(tmp_path: Path) -> None:
    fake = FakeOpenAI([_response('{"status": 1}'), _response('{"status": 2}')])
    with pytest.raises(LLMOutputError):
        _client(fake, tmp_path).complete_json(
            [{"role": "user", "content": "x"}], Answer, agent="a", step=1
        )
    assert [line["ok"] for line in _lines(tmp_path)] == [False, False]
