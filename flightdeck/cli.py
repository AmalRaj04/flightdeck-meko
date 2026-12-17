"""Flightdeck CLI (SPEC §12). Phase 0 commands: `llm-smoke`, `meko-spike`."""

from __future__ import annotations

import asyncio

import typer

from flightdeck.config import Settings

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Flightdeck benchmark CLI")


@app.command("llm-smoke")
def llm_smoke() -> None:
    """One real LLM call, logged to results/spike/calls.jsonl (Phase 0 exit gate)."""
    from flightdeck.llm.smoke import SPIKE_DIR, run_smoke

    settings = Settings()
    if not settings.llm_ready:
        typer.echo("LLM_BASE_URL / LLM_API_KEY / LLM_MODEL not set — fill in .env first.", err=True)
        raise typer.Exit(2)
    usage = run_smoke(settings)
    typer.echo(
        f"ok · model={usage.model} prompt={usage.prompt_tokens} "
        f"(cached={usage.cached_prompt_tokens}) completion={usage.completion_tokens} "
        f"latency={usage.latency_ms:.0f} ms → {SPIKE_DIR / 'calls.jsonl'}"
    )


@app.command("meko-spike")
def meko_spike(
    decline_elicitation: bool = typer.Option(
        False, help="Decline (instead of accept) any confirmation the server asks for."
    ),
    keep_datapack: bool = typer.Option(
        False, help="Keep the spike datapack (for the portal trace check); delete it by hand."
    ),
    write_notes_file: bool = typer.Option(
        True, "--write-notes/--no-write-notes", help="Update docs/meko-api-notes.md."
    ),
) -> None:
    """Verify Meko behaviour (Phase 0) in a throwaway datapack and record the findings."""
    from flightdeck.memory.meko_spike import ICON, NOTES_PATH, SPIKE_DIR, run_spike, write_notes

    settings = Settings()
    if not settings.meko_ready:
        typer.echo("MEKO_MCP_URL / MEKO_API_KEY not set — fill in .env first.", err=True)
        raise typer.Exit(2)
    rec = asyncio.run(
        run_spike(
            settings,
            accept_elicitation=not decline_elicitation,
            keep_datapack=keep_datapack,
        )
    )
    if rec.fatal:
        typer.echo(f"❌ {rec.fatal}", err=True)
    for c in rec.checks.values():
        typer.echo(f"{ICON[c.status]} {c.title}: {c.finding}")
    if write_notes_file:
        write_notes(rec)
        typer.echo(f"notes → {NOTES_PATH}")
    typer.echo(f"raw calls → {SPIKE_DIR / 'meko_calls.jsonl'}")
    if rec.fatal:
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
