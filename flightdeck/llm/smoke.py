"""Phase 0 exit-gate check: one real LLM call, logged with real token counts."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from flightdeck.config import REPO_ROOT, Settings
from flightdeck.llm.client import LLMClient, Usage

SPIKE_DIR = REPO_ROOT / "results" / "spike"


class SmokeAnswer(BaseModel):
    status: str
    hub_closed: bool


def run_smoke(settings: Settings | None = None, log_path: Path | None = None) -> Usage:
    settings = settings or Settings()
    client = LLMClient.from_settings(settings, log_path=log_path or SPIKE_DIR / "calls.jsonl")
    _, usage = client.complete_json(
        [
            {"role": "system", "content": "You are a terse airline operations assistant."},
            {
                "role": "user",
                "content": "Bulletin: the hub is closed until 18:00 due to a winter storm. "
                "Set status to a one-word summary and hub_closed accordingly.",
            },
        ],
        SmokeAnswer,
        agent="smoke",
        step=1,
    )
    return usage
