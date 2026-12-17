from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from flightdeck.config import DEFAULT_RUN_CONFIG, RunConfig, Settings, load_run_config


def test_default_config_matches_spec() -> None:
    cfg = load_run_config()
    assert cfg.scenario.tickets == 40
    assert cfg.agents.frontline == 4 and cfg.agents.frontline_max_steps == 4
    assert cfg.agents.specialist_max_steps == 8
    assert cfg.retrieval.k == 5
    assert cfg.model.temperature == 0
    assert cfg.pricing.cached_input == 0.025


def test_config_hash_is_stable_across_key_order(tmp_path: Path) -> None:
    raw = yaml.safe_load(DEFAULT_RUN_CONFIG.read_text())
    reordered = {k: raw[k] for k in reversed(list(raw))}
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump(reordered))
    assert load_run_config(path).config_hash() == load_run_config().config_hash()


def test_config_hash_changes_with_values() -> None:
    a = RunConfig()
    b = RunConfig.model_validate({"retrieval": {"k": 6}})
    assert a.config_hash() != b.config_hash()


def test_unknown_config_key_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "c.yaml"
    path.write_text("agents:\n  frontline: 4\n  typo_steps: 3\n")
    with pytest.raises(ValueError):
        load_run_config(path)


def test_settings_read_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_BASE_URL", "http://x")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "m")
    monkeypatch.setenv("MEKO_MCP_URL", "")
    monkeypatch.setenv("MEKO_API_KEY", "")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.llm_ready and not s.meko_ready
