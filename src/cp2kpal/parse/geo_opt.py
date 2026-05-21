"""Parser for CP2K GEO_OPT output — extract convergence trajectory."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class GeoOptStep:
    """Data for a single geometry optimization step."""
    step: int
    energy: float | None = None
    step_size: float | None = None
    max_gradient: float | None = None
    rms_gradient: float | None = None
    max_dr: float | None = None
    rms_dr: float | None = None
    scaling_factor: float | None = None
    time_s: float | None = None
    energy_change: float | None = None


@dataclass
class GeoOptResult:
    """Full GEO_OPT trajectory and convergence status."""
    steps: list[GeoOptStep] = field(default_factory=list)
    converged: bool = False
    total_steps: int = 0
    final_energy: float | None = None
    initial_energy: float | None = None
    n_scf_steps: int = 0
    warnings: int = 0


def detect_stage_status(path: Path) -> dict[str, object]:
    """Analyze a CP2K output file and determine the stage status.

    Returns a dict with ``status``, ``failure_reason`` (if any),
    ``converged``, ``final_energy``, ``total_steps``, and ``n_scf_steps``.
    """
    text = path.read_text(encoding="utf-8", errors="replace")

    result: dict[str, object] = {
        "status": "error",
        "failure_reason": None,
        "converged": False,
        "final_energy": None,
        "total_steps": 0,
        "n_scf_steps": 0,
    }

    # Check if cp2k.out exists and has content
    if len(text.strip()) < 50:
        result["failure_reason"] = "Output file is empty or too short"
        return result

    # Detect MPI abort / crash
    if "MPI_Abort" in text:
        result["status"] = "failed"
        result["failure_reason"] = "MPI_Abort — CP2K crashed"
        result["converged"] = False
        # Still try to extract partial geo_opt info
    elif "PROGRAM ENDED AT" not in text:
        result["status"] = "error"
        result["failure_reason"] = "CP2K did not finish — job likely killed"
        return result

    # Parse geo_opt trajectory
    geo = parse_geo_opt(path)

    if geo.converged:
        result["status"] = "completed"
        result["converged"] = True
    elif result["status"] not in ("failed", "error"):
        # Program ended but geo_opt didn't converge
        result["status"] = "failed"
        result["failure_reason"] = "Geometry optimization did not converge"
        result["converged"] = False

    result["final_energy"] = geo.final_energy
    result["total_steps"] = geo.total_steps
    result["n_scf_steps"] = geo.n_scf_steps

    # Check SCF convergence in last step
    if "SCF run NOT converged" in text:
        result["failure_reason"] = "SCF did not converge in the last iteration"
        if result["status"] not in ("error",):
            result["status"] = "failed"

    return result


def parse_geo_opt(path: Path) -> GeoOptResult:
    """Parse a CP2K output file and extract GEO_OPT trajectory.

    Parameters
    ----------
    path:
        Path to ``cp2k.out``.

    Returns
    -------
    GeoOptResult with per-step data and convergence status.
    """
    result = GeoOptResult()
    current: dict[str, Any] = {}
    scf_step_count = 0

    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()

        # Convergence marker (before OPT| filter — this line has no prefix)
        if "GEOMETRY OPTIMIZATION COMPLETED" in stripped:
            result.converged = True

        # SCF step counters
        if stripped.startswith("1 ") or stripped.startswith("2 "):
            scf_step_count += 1

        # OPT| lines
        if not stripped.startswith("OPT|"):
            continue

        body = stripped[4:].strip()  # remove "OPT|" prefix

        if body.startswith("Step number"):
            # Save previous step
            if current:
                _finalize_step(result, current)
            current = {"step": int(body.split()[-1])}

        elif "Total energy" in body and "[" in body:
            try:
                current["energy"] = float(body.split()[-1])
            except ValueError:
                pass

        elif body.startswith("Step size") and "converged" not in body.lower():
            try:
                current["step_size"] = float(body.split()[-1])
            except ValueError:
                pass

        elif body.startswith("Maximum gradient"):
            try:
                val = float(body.split()[-1])
                if "converged" not in body.lower():
                    current["max_gradient"] = val
            except ValueError:
                pass

        elif body.startswith("RMS gradient"):
            try:
                val = float(body.split()[-1])
                if "converged" not in body.lower():
                    current["rms_gradient"] = val
            except ValueError:
                pass

        elif body.startswith("Scaling factor"):
            try:
                current["scaling_factor"] = float(body.split()[-1])
            except ValueError:
                pass

        elif body.startswith("Used time"):
            try:
                current["time_s"] = float(body.split()[-1])
            except ValueError:
                pass

        elif body.startswith("Effective energy change") or body.startswith("Predicted energy change"):
            try:
                current["energy_change"] = float(body.split()[-1])
            except ValueError:
                pass

        # Warning count
        elif "The number of warnings" in stripped:
            try:
                result.warnings = int(body.split()[-1])
            except ValueError:
                pass

    # Save last step
    if current:
        _finalize_step(result, current)

    if result.steps:
        result.initial_energy = result.steps[0].energy
        result.final_energy = result.steps[-1].energy
        result.total_steps = len(result.steps)

    result.n_scf_steps = scf_step_count
    return result


def _finalize_step(result: GeoOptResult, data: dict[str, Any]) -> None:
    step = GeoOptStep(
        step=data.get("step", len(result.steps) + 1),
        energy=data.get("energy"),
        step_size=data.get("step_size"),
        max_gradient=data.get("max_gradient"),
        rms_gradient=data.get("rms_gradient"),
        max_dr=data.get("max_dr"),
        rms_dr=data.get("rms_dr"),
        scaling_factor=data.get("scaling_factor"),
        time_s=data.get("time_s"),
        energy_change=data.get("energy_change"),
    )
    result.steps.append(step)