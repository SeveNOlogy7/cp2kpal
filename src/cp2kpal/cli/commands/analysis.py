"""cp2kpal analysis – visualize CP2K calculation output."""
from __future__ import annotations

from pathlib import Path

import typer

from cp2kpal.analysis.plots import plot_geo_opt
from cp2kpal.cli.output import CliError, print_data
from cp2kpal.parse.geo_opt import parse_geo_opt

app = typer.Typer(help="Analyze and visualize CP2K calculation outputs.")


@app.command("geo-opt")
def geo_opt(
    stage_dir: Path = typer.Argument(
        ..., help="Stage attempt directory (e.g. runs/<run_id>/pristine_opt_attempt1)",
    ),
) -> None:
    """Parse GEO_OPT output and generate convergence plots in <stage_dir>/analysis/.

    Scans ``<stage_dir>/outputs/cp2k.out`` and writes PNG plots to
    ``<stage_dir>/analysis/``.
    """
    resolved = stage_dir.resolve()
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