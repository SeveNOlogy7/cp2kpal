"""cp2kpal analysis – visualize GEO_OPT convergence from CP2K output."""

from __future__ import annotations

from pathlib import Path

import typer

from cp2kpal.analysis.plots import plot_geo_opt
from cp2kpal.cli.output import CliError, print_data
from cp2kpal.parse.geo_opt import parse_geo_opt


def register(main_app: typer.Typer) -> None:
    """Register analysis subcommand on the main app."""

    @main_app.command("analysis")
    def analysis(
        run_dir: Path = typer.Argument(..., help="Run directory containing stage attempt dirs"),
        stage: str = typer.Option(
            "pristine_opt_attempt1",
            "--stage", "-s",
            help="Stage attempt subdirectory name (e.g. initial_opt_attempt1)",
        ),
        output_dir: str | None = typer.Option(
            None,
            "--output", "-o",
            help="Output subdirectory under run_dir (default: analysis/<stage>)",
        ),
    ) -> None:
        """Parse GEO_OPT output and generate convergence plots.

        Scans ``<run_dir>/<stage>/outputs/cp2k.out``, extracts the
        geometry optimization trajectory, and writes PNG plots to
        ``<run_dir>/<outdir>/``.
        """
        resolved = run_dir.resolve()
        stage_dir = resolved / stage
        cp2k_out = stage_dir / "outputs" / "cp2k.out"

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

        out = resolved / (output_dir or f"analysis/{stage}")
        paths = plot_geo_opt(result, out)

        print_data([
            {
                "stage": stage,
                "steps": result.total_steps,
                "converged": result.converged,
                "energy_initial": f"{result.initial_energy:.6f}" if result.initial_energy else "N/A",
                "energy_final": f"{result.final_energy:.6f}" if result.final_energy else "N/A",
                "output_dir": str(out),
                "files": len(paths),
            }
        ])