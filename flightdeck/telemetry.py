"""Append-only JSONL telemetry (SPEC §11.2). Every LLM and Meko call is logged at the source."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class JsonlWriter:
    """Appends one JSON object per line. Creates parent folders on first write."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def write(self, record: BaseModel | dict[str, Any]) -> None:
        data = record.model_dump(mode="json") if isinstance(record, BaseModel) else record
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(data, ensure_ascii=False, default=str) + "\n")


class CallRecord(BaseModel):
    """One LLM call — the `calls.jsonl` line schema (SPEC §11.2)."""

    ts: str
    ticket_id: str | None
    agent: str
    step: int
    prompt_tokens: int
    cached_prompt_tokens: int | None
    uncached_prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    model: str
    cache_hit: bool = False
    retry: bool = False
    ok: bool = True
    error: str | None = None


class MekoCallRecord(BaseModel):
    """One Meko call — the `meko_calls.jsonl` line schema (SPEC §11.2)."""

    ts: str
    tool: str
    latency_ms: float
    n_results: int | None
    ok: bool
    error: str | None = None


# Values under these keys identify a person (the account holder, an invitee, ...);
# they are never written to results or docs.
_PERSON_PREFIXES = ("owner", "user", "promoted_by", "created_by", "invited_by", "author", "member")


def _is_private_key(key: str) -> bool:
    k = key.lower()
    if "email" in k or k in ("user_id", "owner_id", "display_name", "full_name"):
        return True
    return k.endswith("_name") and any(p in k for p in _PERSON_PREFIXES)


def scrub(value: Any) -> Any:
    """Replace personal values (names, emails, user ids) before anything is saved."""
    if isinstance(value, dict):
        return {k: "<redacted>" if _is_private_key(str(k)) else scrub(v) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, str) and "@" in value and "." in value.split("@")[-1]:
        return "<redacted-email>" if " " not in value.strip() else value
    return value
