"""Live LLM check. Run with `uv run pytest -m llm` once LLM_* are in .env."""

from __future__ import annotations

from pathlib import Path

import pytest

from flightdeck.config import Settings
from flightdeck.llm.smoke import run_smoke

pytestmark = pytest.mark.llm


def test_one_real_call_has_token_counts(tmp_path: Path) -> None:
    settings = Settings()
    if not settings.llm_ready:
        pytest.skip("LLM_BASE_URL / LLM_API_KEY / LLM_MODEL not set")
    usage = run_smoke(settings, log_path=tmp_path / "calls.jsonl")
    assert usage.prompt_tokens > 0 and usage.completion_tokens > 0
    assert (tmp_path / "calls.jsonl").read_text().strip()
