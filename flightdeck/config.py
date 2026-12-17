"""Configuration: secrets/endpoints from `.env`, run parameters from YAML (SPEC §2)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RUN_CONFIG = REPO_ROOT / "bench" / "configs" / "default.yaml"


class Settings(BaseSettings):
    """Endpoints and secrets. Read from the environment and `.env` (never committed)."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout_s: float = 60.0
    llm_cache: Literal["on", "off"] = "on"

    meko_mcp_url: str = ""
    meko_api_key: str = ""
    meko_owner_role: str = "owner"
    meko_datapack_prefix: str = "fd-"
    # How the API key is sent. Default `Authorization: Bearer <key>`; [VERIFY] in Phase 0.
    meko_auth_header: str = "Authorization"
    meko_auth_scheme: str = "Bearer"

    @property
    def llm_ready(self) -> bool:
        return bool(self.llm_base_url and self.llm_api_key and self.llm_model)

    @property
    def meko_ready(self) -> bool:
        return bool(self.meko_mcp_url and self.meko_api_key)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ScenarioCfg(_Strict):
    tickets: int = Field(40, ge=30)
    situations: int = Field(10, ge=8, le=12)
    near_miss_pairs: int = Field(2, ge=1)
    change_events: int = Field(3, ge=2, le=3)
    repeat_share_min: float = Field(0.6, ge=0.0, le=1.0)


class AgentsCfg(_Strict):
    frontline: int = Field(4, ge=1)
    frontline_max_steps: int = Field(4, ge=1)
    specialist_max_steps: int = Field(8, ge=1)


class RetrievalCfg(_Strict):
    k: int = Field(5, ge=1)
    context_token_budget: int = Field(2500, ge=100)


class ApprovalCfg(_Strict):
    latency_tickets: int = Field(2, ge=0)


class ConcurrencyCfg(_Strict):
    step_cost_min: int = 2
    tool_cost_min: int = 1
    claim_timeout_min: int = 30


class ModelCfg(_Strict):
    temperature: float = 0.0
    max_tokens: int = 800


class PricingCfg(_Strict):
    """Reference prices, USD per 1M tokens."""

    input: float = 0.10
    cached_input: float = 0.025
    output: float = 0.40


class RunConfig(_Strict):
    scenario: ScenarioCfg = ScenarioCfg()
    agents: AgentsCfg = AgentsCfg()
    retrieval: RetrievalCfg = RetrievalCfg()
    approval: ApprovalCfg = ApprovalCfg()
    concurrency: ConcurrencyCfg = ConcurrencyCfg()
    model: ModelCfg = ModelCfg()
    pricing: PricingCfg = PricingCfg()

    def config_hash(self, length: int = 8) -> str:
        """Short sha256 of the canonical JSON form; stable across key order and formatting."""
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()[:length]


def load_run_config(path: Path | str = DEFAULT_RUN_CONFIG) -> RunConfig:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return RunConfig.model_validate(raw)
