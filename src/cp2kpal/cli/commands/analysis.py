"""cp2kpal analysis – visualize CP2K calculation output."""
from __future__ import annotations

from pathlib import Path

import typer

from cp2kpal.analysis.plots import plot_geo_opt
from cp2kpal.cli.output import CliError, print_data
from cp2kpal.parse.geo_opt import parse_geo_opt
from cp2kpal.research.store import find_research_root, list_runs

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


def register(main_app: typer.Typer) -> None:
    """Register analysis sub-typer on the main app."""
    main_app.add_typer(app, name="analysis")