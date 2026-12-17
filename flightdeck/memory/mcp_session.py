"""Thin, logged wrapper around a Meko MCP connection (streamable HTTP, ADR-13).

Used by the Phase 0 spike now and by `MekoBackend` in Phase 4. It knows nothing
about setups or agents: it lists tools, fits arguments to each tool's live input
schema, calls tools, parses their payloads and logs every call.
"""

from __future__ import annotations

import difflib
import json
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from flightdeck.config import Settings
from flightdeck.telemetry import JsonlWriter, MekoCallRecord, scrub, utc_now_iso


class MekoToolError(RuntimeError):
    """The server answered a tool call with isError=true (or the call raised)."""


class MekoToolMissingError(KeyError):
    """The tool is not in the server's tools/list."""


@dataclass
class ToolInfo:
    name: str
    description: str
    input_schema: dict[str, Any]

    @property
    def properties(self) -> dict[str, Any]:
        props = self.input_schema.get("properties") or {}
        return props if isinstance(props, dict) else {}

    @property
    def required(self) -> list[str]:
        req = self.input_schema.get("required") or []
        return [str(r) for r in req] if isinstance(req, list) else []


def parse_payload(result: Any) -> Any:
    """Structured content if present, else the JSON of the text content, else the raw text."""
    structured = getattr(result, "structured_content", None)
    if structured is not None:
        return structured
    raw = [getattr(c, "text", None) for c in (getattr(result, "content", None) or [])]
    texts: list[str] = [t for t in raw if isinstance(t, str)]
    if not texts:
        return None
    joined = "\n".join(texts)
    try:
        return json.loads(joined)
    except json.JSONDecodeError:
        if len(texts) > 1:
            try:
                return [json.loads(t) for t in texts]
            except json.JSONDecodeError:
                pass
        return joined


def find_key(payload: Any, keys: tuple[str, ...]) -> Any:
    """Depth-first search for the first value stored under any of `keys`."""
    if isinstance(payload, dict):
        for k in keys:
            if k in payload and payload[k] not in (None, ""):
                return payload[k]
        for v in payload.values():
            found = find_key(v, keys)
            if found is not None:
                return found
    elif isinstance(payload, list):
        for item in payload:
            found = find_key(item, keys)
            if found is not None:
                return found
    return None


def find_list(payload: Any) -> list[Any] | None:
    """The first list in the payload (usually the search hits)."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("results", "hits", "memories", "items", "data", "documents", "chunks"):
            if isinstance(payload.get(key), list):
                return list(payload[key])
        for v in payload.values():
            found = find_list(v)
            if found is not None:
                return found
    return None


# Alternative argument names we accept when the live schema uses a different one.
ARG_ALIASES: dict[str, tuple[str, ...]] = {
    "limit": ("top_k", "k", "max_results"),
    "memory_ids": ("ids", "memory_id_list"),
    "memory_id": ("id",),
    "datapack_id": ("datapack", "pack_id"),
    "text": ("content", "memory"),
    "query": ("q", "search_query"),
    "filename": ("file_name", "name"),
}


@dataclass
class FitResult:
    args: dict[str, Any]
    dropped: list[str] = field(default_factory=list)
    missing_required: list[str] = field(default_factory=list)


def fit_args(tool: ToolInfo, desired: dict[str, Any]) -> FitResult:
    """Map desired args onto the tool's real schema; drop unknown ones and report gaps."""
    props = tool.properties
    if not props:  # schema-less tool: send as is
        return FitResult(args=dict(desired))
    out: dict[str, Any] = {}
    dropped: list[str] = []
    for key, value in desired.items():
        if key in props:
            out[key] = value
            continue
        alias = next((a for a in ARG_ALIASES.get(key, ()) if a in props), None)
        if alias is not None:
            out[alias] = value
        else:
            dropped.append(key)
    missing = [r for r in tool.required if r not in out]
    return FitResult(args=out, dropped=dropped, missing_required=missing)


CallObserver = Callable[[str, dict[str, Any], Any, MekoCallRecord], None]


class MekoSession:
    """A connected Meko MCP client with tool discovery and per-call logging."""

    def __init__(self, client: Any, log: JsonlWriter, observer: CallObserver | None = None) -> None:
        self._client = client
        self._log = log
        self._observer = observer
        self.tools: dict[str, ToolInfo] = {}

    async def refresh_tools(self) -> dict[str, ToolInfo]:
        start = time.perf_counter()
        tools: list[Any] = []
        cursor: str | None = None
        while True:
            page = await self._client.list_tools(cursor=cursor)
            tools.extend(page.tools)
            cursor = getattr(page, "next_cursor", None)
            if not cursor:
                break
        self.tools = {
            t.name: ToolInfo(
                name=t.name,
                description=t.description or "",
                input_schema=dict(t.input_schema or {}),
            )
            for t in tools
        }
        self._record("tools/list", {}, None, start, n_results=len(self.tools), ok=True, error=None)
        return self.tools

    def has(self, name: str) -> bool:
        return name in self.tools

    def tool(self, name: str) -> ToolInfo:
        if name not in self.tools:
            close = difflib.get_close_matches(name, list(self.tools), n=4, cutoff=0.4)
            hint = f" (closest: {', '.join(close)})" if close else ""
            raise MekoToolMissingError(f"tool '{name}' not found{hint}")
        return self.tools[name]

    async def call(self, name: str, desired: dict[str, Any]) -> tuple[Any, FitResult]:
        """Call a tool with arguments fitted to its live schema. Raises on isError."""
        info = self.tool(name)
        fit = fit_args(info, desired)
        start = time.perf_counter()
        try:
            result = await self._client.call_tool(name, fit.args)
        except Exception as exc:
            self._record(name, fit.args, None, start, n_results=None, ok=False, error=repr(exc))
            raise MekoToolError(f"{name}: {exc!r}") from exc
        payload = parse_payload(result)
        # Meko also reports some failures as a normal result: {"error": "...", "detail": ...}.
        soft_error = (
            isinstance(payload, dict) and bool(payload.get("error")) and find_list(payload) is None
        )
        if getattr(result, "is_error", False) or soft_error:
            err = payload if isinstance(payload, str) else json.dumps(payload, default=str)
            self._record(name, fit.args, payload, start, n_results=None, ok=False, error=err)
            raise MekoToolError(f"{name}: {err}")
        hits = find_list(payload)
        self._record(
            name,
            fit.args,
            payload,
            start,
            n_results=len(hits) if hits is not None else None,
            ok=True,
            error=None,
        )
        return payload, fit

    def _record(
        self,
        tool: str,
        args: dict[str, Any],
        payload: Any,
        start: float,
        *,
        n_results: int | None,
        ok: bool,
        error: str | None,
    ) -> None:
        rec = MekoCallRecord(
            ts=utc_now_iso(),
            tool=tool,
            latency_ms=round((time.perf_counter() - start) * 1000, 1),
            n_results=n_results,
            ok=ok,
            error=error,
        )
        line = rec.model_dump(mode="json")
        line["args"] = args
        line["payload"] = scrub(payload)
        self._log.write(line)
        if self._observer is not None:
            self._observer(tool, args, payload, rec)


def auth_headers(settings: Settings) -> dict[str, str]:
    scheme = settings.meko_auth_scheme.strip()
    value = f"{scheme} {settings.meko_api_key}" if scheme else settings.meko_api_key
    return {settings.meko_auth_header: value}


@asynccontextmanager
async def connect(
    settings: Settings,
    log: JsonlWriter,
    *,
    elicitation_callback: Any = None,
    observer: CallObserver | None = None,
) -> AsyncIterator[MekoSession]:
    """Open an MCP session to Meko over streamable HTTP with the API key header."""
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client
    from mcp.shared._httpx_utils import create_mcp_http_client

    http_client = create_mcp_http_client(headers=auth_headers(settings))
    transport = streamable_http_client(settings.meko_mcp_url, http_client=http_client)
    async with (
        http_client,
        Client(transport, elicitation_callback=elicitation_callback, cache=None) as client,
    ):
        session = MekoSession(client, log, observer)
        await session.refresh_tools()
        yield session
