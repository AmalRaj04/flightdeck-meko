"""Live Meko connectivity check. Run with `uv run pytest -m meko` once credentials are in .env."""

from __future__ import annotations

from pathlib import Path

import pytest

from flightdeck.config import Settings
from flightdeck.memory.mcp_session import connect
from flightdeck.telemetry import JsonlWriter

pytestmark = pytest.mark.meko


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_connect_and_list_tools(tmp_path: Path) -> None:
    settings = Settings()
    if not settings.meko_ready:
        pytest.skip("MEKO_MCP_URL / MEKO_API_KEY not set")
    async with connect(settings, JsonlWriter(tmp_path / "meko.jsonl")) as session:
        assert session.tools, "server returned no tools"
        assert session.has("memory_add")
