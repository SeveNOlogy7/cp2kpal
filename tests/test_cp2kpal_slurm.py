from __future__ import annotations

from cp2kpal.config import SlurmSettings
from cp2kpal.exec import parse_sacct, render_sbatch


def test_render_sbatch_has_cluster_safe_basics() -> None:
    text = render_sbatch(
        SlurmSettings(
            partition="deimos_l",
            ntasks=120,
            cpus_per_task=1,
            memory_gb=64,
            walltime="16:00:00",
            modules=["cp2k/2025.1"],
        ),
        job_name="tbg-ci-neb",
        command="mpiexec -n 120 cp2k.psmp -i inputs/cp2k.inp -o outputs/cp2k.out",
        extra_env={"OMP_NUM_THREADS": "1"},
    )

    assert "#SBATCH --ntasks=120" in text
    assert "#SBATCH --partition=deimos_l" in text
    assert 'cd "$SLURM_SUBMIT_DIR"' in text
    assert "module load cp2k/2025.1" in text
    assert "export OMP_NUM_THREADS=1" in text
    assert text.endswith("\n")


def test_parse_sacct() -> None:
    states = parse_sacct(
        """
JobID State
123 RUNNING
123.batch COMPLETED
"""
    )

    assert states["123"] == "RUNNING"
    assert states["123.batch"] == "COMPLETED"
