"""Offline tests for the Meko MCP wrapper and spike plumbing (no network)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from flightdeck.config import Settings
from flightdeck.memory.mcp_session import (
    MekoSession,
    MekoToolError,
    MekoToolMissingError,
    ToolInfo,
    auth_headers,
    find_key,
    find_list,
    fit_args,
    parse_payload,
)
from flightdeck.memory.meko_spike import AUTO_BEGIN, AUTO_END, SpikeRecorder, write_notes
from flightdeck.telemetry import JsonlWriter


def _text_result(obj: Any, is_error: bool = False) -> Any:
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return SimpleNamespace(
        structured_content=None, content=[SimpleNamespace(text=text)], is_error=is_error
    )


def test_parse_payload_prefers_structured() -> None:
    r = SimpleNamespace(structured_content={"a": 1}, content=[SimpleNamespace(text="x")])
    assert parse_payload(r) == {"a": 1}
    assert parse_payload(_text_result({"id": "m1"})) == {"id": "m1"}
    assert parse_payload(_text_result("plain text")) == "plain text"


def test_find_key_and_list() -> None:
    payload = {"result": {"memory": {"memory_id": "m-9"}}, "results": [{"text": "a"}]}
    assert find_key(payload, ("memory_id", "id")) == "m-9"
    assert find_list(payload) == [{"text": "a"}]
    assert find_list({"x": {"hits": [1, 2]}}) == [1, 2]


def test_fit_args_uses_aliases_and_reports_gaps() -> None:
    tool = ToolInfo(
        "memory_search",
        "",
        {
            "properties": {"query": {}, "top_k": {}, "datapack_id": {}},
            "required": ["query", "datapack_id"],
        },
    )
    fit = fit_args(tool, {"query": "q", "limit": 5, "run_id": "r"})
    assert fit.args == {"query": "q", "top_k": 5}
    assert fit.dropped == ["run_id"]
    assert fit.missing_required == ["datapack_id"]


def test_auth_header_variants() -> None:
    s = Settings(_env_file=None, meko_api_key="k")  # type: ignore[call-arg]
    assert auth_headers(s) == {"Authorization": "Bearer k"}
    raw = Settings(  # type: ignore[call-arg]
        _env_file=None, meko_api_key="k", meko_auth_header="X-API-Key", meko_auth_scheme=""
    )
    assert auth_headers(raw) == {"X-API-Key": "k"}


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_tools(self, cursor: str | None = None) -> Any:
        tool = SimpleNamespace(
            name="memory_add",
            description="add",
            input_schema={"properties": {"text": {}, "agent_id": {}}, "required": ["text"]},
        )
        return SimpleNamespace(tools=[tool], next_cursor=None)

    async def call_tool(self, name: str, args: dict[str, Any]) -> Any:
        self.calls.append((name, args))
        if args.get("text") == "boom":
            return _text_result("quota exceeded", is_error=True)
        return _text_result({"memory_id": "m-1"})


@pytest.mark.anyio
async def test_session_logs_calls_and_raises_on_error(tmp_path: Path) -> None:
    client = FakeClient()
    session = MekoSession(client, JsonlWriter(tmp_path / "meko.jsonl"))
    await session.refresh_tools()
    payload, fit = await session.call("memory_add", {"text": "hi", "run_id": "r1"})
    assert payload == {"memory_id": "m-1"} and fit.dropped == ["run_id"]
    assert client.calls == [("memory_add", {"text": "hi"})]
    with pytest.raises(MekoToolError):
        await session.call("memory_add", {"text": "boom"})
    with pytest.raises(MekoToolMissingError, match="memory_add"):
        session.tool("memory_ad")
    lines = [json.loads(x) for x in (tmp_path / "meko.jsonl").read_text().splitlines()]
    assert [ln["tool"] for ln in lines] == ["tools/list", "memory_add", "memory_add"]
    assert [ln["ok"] for ln in lines] == [True, True, False]
    assert lines[2]["error"] == "quota exceeded"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_write_notes_keeps_hand_written_sections(tmp_path: Path) -> None:
    notes = tmp_path / "notes.md"
    notes.write_text(f"# Title\n\nintro\n\n{AUTO_BEGIN}\nold\n{AUTO_END}\n\n## Decisions\nmine\n")
    rec = SpikeRecorder()
    chk = rec.check("promote", "memory_promote from code")
    chk.status, chk.finding = "pass", "promoted from code"
    rec.tools = {"memory_promote": {"description": "d", "input_schema": {"type": "object"}}}
    write_notes(rec, notes)
    text = notes.read_text()
    assert "intro" in text and "## Decisions\nmine" in text
    assert "old" not in text
    assert "✅ | memory_promote from code | promoted from code" in text
    assert "<code>memory_promote</code>" in text
    write_notes(rec, notes)  # idempotent: still exactly one block
    assert notes.read_text().count(AUTO_BEGIN) == 1
