"""cp2kpal track – poll remote Slurm jobs to completion, then sync back results.

Usage:
    # Track a specific job ID
    cp2kpal track --job-id 5428131 --host GUANGZHOUXYL

    # Poll every 60s with auto-sync-back
    cp2kpal track --job-id 5428131 --host GUANGZHOUXYL --interval 60 --sync-back

    # One-shot status check
    cp2kpal track --job-id 5428131 --host GUANGZHOUXYL --once

    # Auto-discover tracking dir from a run directory (reads stage.yaml)
    cp2kpal track --run-dir ./runs/run_26ec8d44ab --sync-back
"""

from __future__ import annotations

import shlex
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import typer

from cp2kpal.cli.output import CliError, print_data
from cp2kpal.exec.sync import sync_run_from_remote

# ── Terminal Slurm states that will never transition again ──────────────────

_TERMINAL_STATES = {
    "COMPLETED", "FAILED", "CANCELLED", "TIMEOUT",
    "NODE_FAIL", "PREEMPTED", "OUT_OF_MEMORY", "DEADLINE",
    "BOOT_FAIL",
}


def _is_terminal(state: str) -> bool:
    return state.upper() in _TERMINAL_STATES


def _ssh_run(host: str, cmd: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["ssh", host, cmd],
        capture_output=True, text=True, check=False,
    )


def _sacct_state(host: str, job_id: str) -> str | None:
    """Query the aggregate job state via remote ``sacct``.

    Returns ``COMPLETED``, ``RUNNING``, ``PENDING``, ``FAILED``, etc.,
    or ``None`` if the job has no sacct record yet.
    """
    result = _ssh_run(
        host,
        f"sacct -j {shlex.quote(job_id)} "
        f"--noheader --format=State --parsable2 --allocations",
    )
    if result.returncode != 0:
        return None
    lines = [l.strip() for l in result.stdout.splitlines() if l.strip()]
    return lines[0] if lines else None


def _sacct_detail(host: str, job_id: str) -> str:
    """Return a concise one-liner with elapsed / max_rss / exit_code."""
    result = _ssh_run(
        host,
        f"sacct -j {shlex.quote(job_id)} "
        f"--noheader --format=JobID,State,Elapsed,MaxRSS,ExitCode "
        f"--parsable2",
    )
    if result.returncode != 0:
        return ""
    for line in result.stdout.splitlines():
        parts = [f.strip() for f in line.split("|")]
        if parts[0].strip() == job_id:
            return (
                f"elapsed={parts[2] if len(parts) > 2 else '?'}  "
                f"max_rss={parts[3] if len(parts) > 3 else '?'}  "
                f"exit={parts[4] if len(parts) > 4 else '?'}"
            )
    return ""


def _job_id_from_stage_yaml(run_dir: Path) -> str | None:
    """Read job_id from ``<run_dir>/*/metadata/stage.yaml`` (first match)."""
    for stage_dir in sorted(run_dir.iterdir()):
        stage_yaml = stage_dir / "metadata" / "stage.yaml"
        if stage_yaml.exists():
            import yaml  # type: ignore[import-untyped]
            data = yaml.safe_load(stage_yaml.read_text(encoding="utf-8"))
            jid = data.get("slurm", {}).get("job_id")
            if jid:
                return jid
    return None


def _update_stage_yaml(stage_dir: Path, state: str) -> None:
    """Persist status into stage.yaml."""
    path = stage_dir / "metadata" / "stage.yaml"
    if not path.exists():
        return
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    new_lines: list[str] = []
    found_status = False
    for line in lines:
        if line.startswith("status:"):
            new_lines.append(f"status: {state.lower()}\n")
            found_status = True
        else:
            new_lines.append(line)
    if not found_status:
        new_lines.append(f"status: {state.lower()}\n")
    path.write_text("".join(new_lines), encoding="utf-8")


# ── registration ────────────────────────────────────────────────────────────


def register(main_app: typer.Typer) -> None:
    """Register the ``track`` command on the main cp2kpal app."""

    @main_app.command("track")
    def track(
        job_id: str | None = typer.Option(
            None, "--job-id", "-j",
            help="Slurm job ID (omit to auto-detect from run-dir stage.yaml)",
        ),
        host: str = typer.Option(
            "GUANGZHOUXYL", "--host", "-H",
            help="SSH host alias of the remote cluster",
        ),
        run_dir: Path | None = typer.Option(
            None, "--run-dir", "-d",
            help="Local run directory path (auto-discovers job from stage.yaml)",
        ),
        interval: int = typer.Option(
            30, "--interval", "-i",
            help="Polling interval in seconds",
        ),
        once: bool = typer.Option(
            False, "--once", "-1",
            help="One-shot status check without polling",
        ),
        sync_back: bool = typer.Option(
            False, "--sync-back",
            help="Fetch outputs/logs/metadata from remote when job completes",
        ),
        remote_root: str = typer.Option(
            "/XYFS01/HOME/paratera_xy/pxyl068/tbg-proton/research/runs",
            "--remote-root", "-R",
            help="Remote parent directory for run directories",
        ),
    ) -> None:
        # ── Resolve job_id ──────────────────────────────────────────────
        jid = job_id
        resolved_run_dir: Path | None = None

        if not jid:
            if run_dir is None:
                raise CliError(
                    "NO_JOB_OR_RUN_DIR",
                    "Provide --job-id or --run-dir to auto-discover the job.",
                    suggestion="For a recently submitted run: cp2kpal track --run-dir ./runs/run_xxx",
                )
            resolved_run_dir = run_dir.resolve()
            jid = _job_id_from_stage_yaml(resolved_run_dir)
            if not jid:
                raise CliError(
                    "NO_JOB_IN_STAGE_YAML",
                    f"No job_id found in stage.yaml under {resolved_run_dir}",
                    suggestion="Run cp2kpal submit first, or pass --job-id explicitly.",
                )
        else:
            if run_dir is not None:
                resolved_run_dir = run_dir.resolve()

        # ── Poll loop ───────────────────────────────────────────────────
        print_data([{
            "tracking": f"job {jid}",
            "host": host,
            "mode": "once" if once else f"poll every {interval}s",
        }])

        prev_state: str | None = None

        while True:
            state = _sacct_state(host, jid)
            now = datetime.now(timezone.utc).strftime("%H:%M:%S")

            if state is None:
                if prev_state is not None:
                    pass  # silent repeat of "no record"
                else:
                    print(f"[{now}]  {jid}@{host}:  no sacct record yet (job may be queued)")
            elif state != prev_state:
                detail = _sacct_detail(host, jid)
                msg = f"[{now}]  {jid}@{host}:  {state}"
                if detail:
                    msg += f"  ({detail})"
                print(msg)
                prev_state = state
            # else same state, silent

            if state and _is_terminal(state):
                print(f"\nJob {jid} is {state}.")

                # Update stage.yaml status
                if resolved_run_dir:
                    for stage_dir in sorted(resolved_run_dir.iterdir()):
                        stage_yaml = stage_dir / "metadata" / "stage.yaml"
                        if stage_yaml.exists():
                            _update_stage_yaml(stage_dir, state)

                # Sync back on completion
                if sync_back and resolved_run_dir:
                    print(f"Syncing back from {host}:{remote_root}/{resolved_run_dir.name} ...")
                    try:
                        sync_run_from_remote(
                            local_run_dir=resolved_run_dir,
                            remote_host=host,
                            remote_root=remote_root,
                            patterns=["*/outputs/", "*/logs/", "*/metadata/"],
                        )
                        print("Sync-back complete.")
                    except RuntimeError as exc:
                        print(f"[WARN] Sync-back failed: {exc}")

                break

            if once:
                break

            time.sleep(interval)
