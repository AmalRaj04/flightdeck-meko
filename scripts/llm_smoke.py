"""Run one real LLM call and log it to results/spike/calls.jsonl (Phase 0 exit gate)."""

from flightdeck.cli import app

if __name__ == "__main__":
    app(["llm-smoke"])
