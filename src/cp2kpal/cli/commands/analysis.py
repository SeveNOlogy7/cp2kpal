"""cp2kpal analysis – visualize CP2K calculation output."""
from __future__ import annotations

from pathlib import Path

import typer

from cp2kpal.analysis.plots import plot_geo_opt
from cp2kpal.cli.output import CliError, print_data
from cp2kpal.parse.geo_opt import detect_stage_status, parse_geo_opt
from cp2kpal.provenance.status import update_stage_status
from cp2kpal.research.store import find_research_root, list_runs
from cp2kpal.exec.sync import sync_run_from_remote

app = typer.Typer(help="Analyze and visualize CP2K calculation outputs.")


def _find_stage_dir(run_id: str, stage: str) -> Path:
    """Auto-discover <research>/<project>/exps/<exp>/runs/<run_id>/<stage>/."""
    root = find_research_root()
    for project_dir in root.iterdir():
        if not project_dir.is_dir() or project_dir.name.startswith("."):
            continue
        exps_dir = project_dir / "exps"
        if not exps_dir.is_dir():
            continue
        for exp_dir in exps_dir.iterdir():
            if not exp_dir.is_dir():
                continue
            candidate = exp_dir / "runs" / run_id / stage
            if candidate.is_dir():
                return candidate.resolve()
    raise CliError(
        "STAGE_DIR_NOT_FOUND",
        f"Stage directory not found for run '{run_id}' stage '{stage}'.",
        suggestion="Verify the run_id is correct, or use the full path directly.",
    )


@app.command("geo-opt")
def geo_opt(
    run_id: str = typer.Argument(
        ..., help="Run ID (e.g. run_0efc7a0ca8), or full path to stage directory",
    ),
    stage: str = typer.Option(
        "pristine_opt_attempt1",
        "--stage", "-s",
        help="Stage attempt directory name (e.g. initial_opt_attempt1)",
    ),
) -> None:
    """Parse GEO_OPT output and generate convergence plots in <stage_dir>/analysis/.

    Scans ``<stage_dir>/outputs/cp2k.out`` and writes PNG plots to
    ``<stage_dir>/analysis/``.

    The stage directory is auto-discovered under the research hierarchy:
    ``research/<project>/exps/<exp>/runs/<run_id>/<stage>/``.
    """
    # Accept full path or auto-discover
    candidate = Path(run_id)
    if candidate.is_dir():
        resolved = candidate.resolve()
    else:
        resolved = _find_stage_dir(run_id, stage)

    cp2k_out = resolved / "outputs" / "cp2k.out"

    if not cp2k_out.exists():
        raise CliError(
            "CP2K_OUT_NOT_FOUND",
            f"CP2K output not found: {cp2k_out}",
            path=str(cp2k_out),
            suggestion="Run cp2kpal sync-back first to pull outputs from HPC.",
        )

    result = parse_geo_opt(cp2k_out)

    if not result.steps:
        raise CliError(
            "NO_GEO_OPT_DATA",
            f"No GEO_OPT steps found in {cp2k_out}",
            path=str(cp2k_out),
            suggestion="Check that the output file contains a geometry optimization run.",
        )

    out = resolved / "analysis"
    paths = plot_geo_opt(result, out)

    print_data([
        {
            "stage": resolved.name,
            "steps": result.total_steps,
            "converged": result.converged,
            "energy_initial": f"{result.initial_energy:.6f}" if result.initial_energy else "N/A",
            "energy_final": f"{result.final_energy:.6f}" if result.final_energy else "N/A",
            "output_dir": str(out),
            "files": len(paths),
        }
    ])


@app.command("sync-status")
def sync_status(
    run_id: str = typer.Argument(..., help="Run ID (e.g. run_0efc7a0ca8) or full path to stage dir"),
    stage: str = typer.Option("pristine_opt_attempt1", "--stage", "-s",
                              help="Stage attempt directory name"),
    remote_host: str | None = typer.Option(None, "--remote-host", "-H",
                                            help="Pull outputs from remote HPC before checking (optional)"),
    remote_root: str = typer.Option(
        "/HOME/paratera_xy/pxyl068/cp2kpal/runs",
        "--remote-root", "-R",
        help="Remote parent directory (used with --remote-host)",
    ),
) -> None:
    """Pull outputs from HPC, detect stage status, and update metadata.

    Scans ``<stage_dir>/outputs/cp2k.out``, analyzes the result, and
    updates ``<stage_dir>/metadata/stage.yaml`` with the detected
    status (``completed``, ``failed``, ``error``) and convergence info.
    """
    candidate = Path(run_id)
    if candidate.is_dir():
        resolved = candidate.resolve()
    else:
        resolved = _find_stage_dir(run_id, stage)

    # Optional: pull from remote first
    if remote_host:
        sync_run_from_remote(
            local_run_dir=resolved.parent.parent,
            remote_host=remote_host,
            remote_root=remote_root,
            patterns=[f"{resolved.name}/outputs/", f"{resolved.name}/logs/"],
            dry_run=False,
        )

    cp2k_out = resolved / "outputs" / "cp2k.out"
    if not cp2k_out.exists():
        raise CliError(
            "CP2K_OUT_NOT_FOUND",
            f"CP2K output not found: {cp2k_out}",
            path=str(cp2k_out),
            suggestion="Use --remote-host to pull from HPC first.",
        )

    status_info = detect_stage_status(cp2k_out)
    new_status = status_info["status"]
    assert isinstance(new_status, str)

    extra_update: dict[str, object] = {}
    if status_info.get("converged") is not None:
        extra_update["converged"] = status_info["converged"]
    if status_info.get("final_energy") is not None:
        extra_update["final_energy"] = status_info["final_energy"]
    if status_info.get("total_steps") is not None:
        extra_update["total_steps"] = status_info["total_steps"]

    failure = status_info.get("failure_reason")
    update_stage_status(
        resolved,
        status=new_status,
        failure_reason=str(failure) if failure else None,
        extra=extra_update,
    )

    print_data([{
        "stage": resolved.name,
        "status": new_status,
        "converged": status_info.get("converged", False),
        "final_energy": status_info.get("final_energy", "N/A"),
        "failure_reason": failure or "",
    }])


def register(main_app: typer.Typer) -> None:
    """Register analysis sub-typer on the main app."""
    main_app.add_typer(app, name="analysis")