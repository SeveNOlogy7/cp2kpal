"""Plotting utilities for CP2K GEO_OPT trajectory analysis."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # non-interactive backend

import matplotlib.pyplot as plt

from cp2kpal.parse.geo_opt import GeoOptResult


def plot_geo_opt(result: GeoOptResult, output_dir: Path) -> list[Path]:
    """Generate all GEO_OPT diagnostic plots.

    Parameters
    ----------
    result:
        Parsed GEO_OPT trajectory.
    output_dir:
        Directory to write PNG files into.

    Returns
    -------
    List of generated file paths.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []

    steps = [s.step for s in result.steps]
    energies = [s.energy for s in result.steps]
    rms_grads = [s.rms_gradient for s in result.steps]
    max_grads = [s.max_gradient for s in result.steps]
    step_sizes = [s.step_size for s in result.steps]
    times = [s.time_s for s in result.steps]

    # ── 1. Energy convergence ──────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(10, 5))
    if any(e is not None for e in energies):
        ax.plot(steps, energies, "o-", color="#1f77b4", markersize=3)
        ax.set_xlabel("GEO_OPT step")
        ax.set_ylabel("Total energy [hartree]")
        ax.set_title(f"Energy convergence  ({result.total_steps} steps, {'converged' if result.converged else 'not converged'})")
        ax.grid(True, alpha=0.3)
        if result.initial_energy and result.final_energy:
            delta = result.final_energy - result.initial_energy
            ax.annotate(f"ΔE = {delta:.6f} Ha", xy=(0.7, 0.9), xycoords="axes fraction",
                        fontsize=10, bbox=dict(boxstyle="round", fc="wheat", alpha=0.5))
        p = output_dir / "energy_convergence.png"
        fig.savefig(p, dpi=150, bbox_inches="tight")
        plt.close(fig)
        paths.append(p)

    # ── 2. RMS gradient convergence ────────────────────────────────────
    if any(g is not None for g in rms_grads):
        fig, ax = plt.subplots(figsize=(10, 5))
        ax.plot(steps, rms_grads, "s-", color="#d62728", markersize=3, label="RMS gradient")
        ax.axhline(y=0.0003, color="gray", linestyle="--", alpha=0.5, label="Convergence limit")
        ax.set_yscale("log")
        ax.set_xlabel("GEO_OPT step")
        ax.set_ylabel("RMS gradient [hartree/bohr]")
        ax.set_title("RMS gradient convergence")
        ax.legend()
        ax.grid(True, alpha=0.3)
        p = output_dir / "rms_gradient.png"
        fig.savefig(p, dpi=150, bbox_inches="tight")
        plt.close(fig)
        paths.append(p)

    # ── 3. Energy + RMS gradient dual-axis ─────────────────────────────
    if any(e is not None for e in energies) and any(g is not None for g in rms_grads):
        fig, ax1 = plt.subplots(figsize=(10, 5))
        color1 = "#1f77b4"
        ax1.plot(steps, energies, "o-", color=color1, markersize=3, label="Energy")
        ax1.set_xlabel("GEO_OPT step")
        ax1.set_ylabel("Total energy [hartree]", color=color1)
        ax1.tick_params(axis="y", labelcolor=color1)

        ax2 = ax1.twinx()
        color2 = "#d62728"
        ax2.plot(steps, rms_grads, "s-", color=color2, markersize=3, label="RMS gradient")
        ax2.set_yscale("log")
        ax2.set_ylabel("RMS gradient [hartree/bohr]", color=color2)
        ax2.tick_params(axis="y", labelcolor=color2)

        fig.suptitle("Energy and RMS gradient")
        fig.tight_layout()
        p = output_dir / "energy_gradient_dual.png"
        fig.savefig(p, dpi=150, bbox_inches="tight")
        plt.close(fig)
        paths.append(p)

    # ── 4. Step size ───────────────────────────────────────────────────
    if any(s is not None for s in step_sizes):
        fig, ax = plt.subplots(figsize=(10, 5))
        ax.plot(steps, step_sizes, "^--", color="#2ca02c", markersize=3)
        ax.set_yscale("log")
        ax.set_xlabel("GEO_OPT step")
        ax.set_ylabel("Step size [bohr]")
        ax.set_title("Step size per iteration")
        ax.grid(True, alpha=0.3)
        p = output_dir / "step_size.png"
        fig.savefig(p, dpi=150, bbox_inches="tight")
        plt.close(fig)
        paths.append(p)

    # ── 5. Wall time per step ──────────────────────────────────────────
    if any(t is not None for t in times):
        fig, ax = plt.subplots(figsize=(10, 5))
        ax.plot(steps, times, "o-", color="#9467bd", markersize=3)
        ax.set_xlabel("GEO_OPT step")
        ax.set_ylabel("Wall time [s]")
        ax.set_title("Time per geometry step")
        ax.grid(True, alpha=0.3)
        p = output_dir / "wall_time.png"
        fig.savefig(p, dpi=150, bbox_inches="tight")
        plt.close(fig)
        paths.append(p)

    # ── Summary text ───────────────────────────────────────────────────
    summary = output_dir / "summary.txt"
    lines = [
        "GEO_OPT Analysis Summary",
        "=" * 40,
        f"Total steps:       {result.total_steps}",
        f"Converged:         {result.converged}",
        f"Initial energy:    {result.initial_energy:.8f} Ha" if result.initial_energy else "Initial energy:    N/A",
        f"Final energy:      {result.final_energy:.8f} Ha" if result.final_energy else "Final energy:      N/A",
        "",
        f"SCF iterations:    {result.n_scf_steps}",
        f"Warnings:          {result.warnings}",
    ]
    summary.write_text("\n".join(str(l) for l in lines), encoding="utf-8")
    paths.append(summary)

    return paths