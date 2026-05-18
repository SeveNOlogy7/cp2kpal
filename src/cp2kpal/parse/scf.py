"""Generic CP2K output parsing utilities.

Provides SCF convergence detection, energy extraction, and output
classification that work for any CP2K calculation (GEO_OPT, BAND, etc.).
"""

from __future__ import annotations

import re
from enum import Enum
from typing import TypedDict


class ResultStatus(str, Enum):
    """Classification of a CP2K output file."""

    VALID = "valid"
    NONCONVERGED = "nonconverged"
    FAILED = "failed"
    INTERRUPTED = "interrupted"
    MALFORMED = "malformed"


class ScfEvidence(TypedDict, total=False):
    """Structured evidence extracted from a CP2K output file."""

    scf_converged: bool | None
    geo_opt_converged: bool | None
    energy_force_stable: bool | None
    scf_iterations: int | None
    final_energy: float | None
    max_force: float | None
    has_failure_marker: bool
    has_walltime_marker: bool
    has_nonconverged_marker: bool


def parse_scf_evidence(text: str) -> ScfEvidence:
    """Extract convergence evidence from CP2K output text.

    Returns a dict with SCF convergence status, geometry optimization status,
    final energy, max force, and failure markers.
    """
    upper = text.upper()
    scf_not_converged = bool(
        re.search(r"SCF[^\n]*(?:NOT\s+CONVERGED|DID\s+NOT\s+CONVERGE)", upper)
    )
    scf_converged = bool(
        re.search(r"SCF[^\n]*(?:CONVERGED|CONVERGENCE\s+REACHED)", upper)
    ) and not scf_not_converged
    geo_not_converged = bool(
        re.search(r"GEOMETRY[^\n]*(?:NOT\s+CONVERGED|DID\s+NOT\s+CONVERGE)", upper)
        or re.search(
            r"MAXIMUM\s+NUMBER\s+OF\s+OPTIMIZATION\s+STEPS\s+REACHED", upper
        )
    )
    geo_converged = bool(
        re.search(
            r"(?:GEOMETRY\s+OPTIMIZATION|GEO_OPT)[^\n]*(?:CONVERGED|COMPLETED)",
            upper,
        )
    ) and not geo_not_converged

    scf_iterations: int | None = None
    for pattern in (
        r"SCF[^\n]*(?:AFTER|IN)\s+(\d+)\s+(?:STEPS|ITERATIONS)",
        r"SCF\s+ITERATIONS?\s*[:=]\s*(\d+)",
        r"LEAVING\s+INNER\s+SCF\s+LOOP\s+AFTER\s+REACHING\s+(\d+)\s+STEPS",
    ):
        match = re.search(pattern, upper)
        if match:
            scf_iterations = int(match.group(1))
            break

    final_energy: float | None = None
    energy_matches = re.findall(
        r"^\s*(?:FINAL\s+ENERGY|TOTAL\s+ENERGY)\s*[:=]\s*([-+0-9.eE]+)",
        text,
        flags=re.IGNORECASE | re.MULTILINE,
    )
    if energy_matches:
        final_energy = float(energy_matches[-1])

    max_force: float | None = None
    force_match = re.search(
        r"(?:MAX(?:IMUM)?\s+FORCE|MAX_FORCE)\s*[:=]\s*([-+0-9.eE]+)",
        text,
        flags=re.IGNORECASE,
    )
    if force_match:
        max_force = float(force_match.group(1))

    return ScfEvidence(
        scf_converged=scf_converged if scf_converged or scf_not_converged else None,
        geo_opt_converged=geo_converged if geo_converged or geo_not_converged else None,
        energy_force_stable=(
            final_energy is not None
            and max_force is not None
            and max_force < 0.05
        )
        if final_energy is not None or max_force is not None
        else None,
        scf_iterations=scf_iterations,
        final_energy=final_energy,
        max_force=max_force,
        has_failure_marker="ERROR" in upper or "ABORT" in upper,
        has_walltime_marker="WALLTIME" in upper or "TIME LIMIT" in upper,
        has_nonconverged_marker=scf_not_converged or geo_not_converged,
    )


def classify_scf_output(
    text: str,
) -> tuple[ResultStatus, str | None, ScfEvidence]:
    """Classify a CP2K output file by convergence status.

    Returns (status, reason, evidence).
    """
    evidence = parse_scf_evidence(text)
    if evidence["has_walltime_marker"]:
        return ResultStatus.INTERRUPTED, "walltime interruption", evidence
    if evidence["scf_converged"] is False:
        return ResultStatus.NONCONVERGED, "SCF did not converge", evidence
    if evidence["geo_opt_converged"] is False:
        return (
            ResultStatus.NONCONVERGED,
            "geometry optimization did not converge",
            evidence,
        )
    if evidence["has_failure_marker"]:
        return ResultStatus.FAILED, "CP2K failure marker", evidence
    if evidence["scf_converged"] is True and evidence["geo_opt_converged"] is True:
        return ResultStatus.VALID, None, evidence
    if evidence["scf_converged"] is True:
        return ResultStatus.VALID, None, evidence
    return ResultStatus.MALFORMED, "missing SCF convergence evidence", evidence


def parse_energy_series(text: str) -> list[float]:
    """Extract NEB energy series from CP2K output.

    Looks for ``NEB_ENERGIES_EV = ...`` pattern.
    """
    match = re.search(
        r"NEB_ENERGIES_EV\s*[:=]\s*([^\n]+)", text, flags=re.IGNORECASE
    )
    if not match:
        return []
    return [
        float(value.strip()) for value in match.group(1).split(",") if value.strip()
    ]
