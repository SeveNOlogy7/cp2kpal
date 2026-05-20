"""SLURM script generation and submission for CP2K workloads.

Known cluster constraints (GUANGZHOUXYL):
  - Valid partitions: mars_l, deimos_l
  - CP2K module: cp2k/2025.1-gcc-9.5.0-mpich-3.4.3-ch4
  - Run sbatch from the stage directory so relative paths land correctly
"""

from __future__ import annotations

import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from ..config.models import SlurmSettings


def _mpi_flag(launcher: str) -> str:
    """Return the correct MPI flag for the given launcher."""
    return "-n" if launcher in ("mpirun",) else "-np"


def render_sbatch(
    settings: SlurmSettings,
    *,
    job_name: str,
    command: str,
    ntasks: int | None = None,
    chdir: Path | None = None,
    array: str | None = None,
    output: str = "logs/slurm.out",
    error: str = "logs/slurm.err",
    extra_env: dict[str, str] | None = None,
    pre_commands: list[str] | None = None,
) -> str:
    """Render a SLURM submission script.

    When *chdir* is provided the ``#SBATCH --chdir=`` directive is set so
    Slurm changes to that directory before launching the job.  When *chdir* is
    ``None`` the script uses ``cd \"$SLURM_SUBMIT_DIR\"`` so the job runs
    from wherever it was submitted, which lets callers ``sbatch`` the script
    while standing in the stage directory.
    """
    task_count = ntasks if ntasks is not None else settings.ntasks
    lines = [
        "#!/usr/bin/env bash",
        f"#SBATCH --job-name={job_name}",
        f"#SBATCH --partition={settings.partition}",
        f"#SBATCH --ntasks={task_count}",
        f"#SBATCH --cpus-per-task={settings.cpus_per_task}",
        f"#SBATCH --mem={settings.memory_gb}G",
        f"#SBATCH --time={settings.walltime}",
        f"#SBATCH --output={output}",
        f"#SBATCH --error={error}",
    ]
    if chdir is not None:
        lines.append(f"#SBATCH --chdir={chdir.resolve().as_posix()}")
    if settings.account:
        lines.append(f"#SBATCH --account={settings.account}")
    if array:
        lines.append(f"#SBATCH --array={array}")

    lines.extend(["", "set -euo pipefail", ""])
    if chdir is None:
        lines.append('cd "$SLURM_SUBMIT_DIR"')
        lines.append("")

    # Module loading (portable: source module init if module not yet available)
    if settings.modules:
        if settings.module_init_script:
            script = settings.module_init_script
            lines.extend([
                f"if ! type module >/dev/null 2>&1 && [ -f {script} ]; then",
                f"  . {script}",
                "fi",
            ])
        for mod in settings.modules:
            lines.append(f"module load {mod}")
        lines.append("")

    # Ensure output directories exist
    lines.append("mkdir -p logs outputs")
    lines.append("")

    # Extra environment variables (from config + runtime)
    all_extra = dict(settings.extra_env)
    if extra_env:
        all_extra.update(extra_env)
    if all_extra:
        for k, v in all_extra.items():
            lines.append(f"export {k}={v}")
        lines.append("")

    # OpenMP settings
    lines.extend([
        f"export OMP_NUM_THREADS={settings.cpus_per_task}",
        "export OMP_PROC_BIND=spread",
        "export OMP_PLACES=cores",
        "",
    ])

    # Pre-commands (e.g. data staging)
    if pre_commands:
        lines.extend(pre_commands)
        lines.append("")

    lines.append(command)
    return "\n".join(lines) + "\n"


def write_sbatch(path: Path, text: str) -> Path:
    """Write *text* to *path* with Unix line endings; create parent dirs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
    return path


def submit_sbatch(script_path: Path, *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Submit a Slurm batch script via ``sbatch``."""
    return subprocess.run(
        ["sbatch", str(script_path)],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def checked_at() -> str:
    """Return current UTC timestamp for status tracking."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def command_available(name: str) -> bool:
    """Check if a shell command is available on PATH."""
    return shutil.which(name) is not None


def slurm_available() -> bool:
    """Check whether ``sbatch`` is available on PATH."""
    return command_available("sbatch")


def validate_slurm_settings(settings: SlurmSettings) -> list[str]:
    """Return a list of warnings about potentially problematic Slurm settings."""
    warnings: list[str] = []
    if not settings.partition:
        warnings.append("Slurm partition is not set")
    if not settings.walltime:
        warnings.append("Slurm walltime is not set")
    if not settings.modules:
        warnings.append("No modules configured — CP2K may not be available on PATH")
    return warnings


def sacct_status(job_id: str, *, cwd: Path | None = None) -> str | None:
    """Query the status of a Slurm job via ``sacct``."""
    result = subprocess.run(
        ["sacct", "-j", job_id, "--noheader", "--format=State", "--parsable2"],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    return lines[0] if lines else None


def parse_sacct(output: str) -> list[dict[str, str]]:
    """Parse ``sacct`` tabular output into a list of dicts."""
    rows: list[dict[str, str]] = []
    for line in output.splitlines():
        parts = [field.strip() for field in line.split("|")]
        if len(parts) >= 2:
            rows.append({"job_id": parts[0], "state": parts[1]})
    return rows


def render_wrapper_script(
    *,
    stages: list[str],
    sbatch_command: str,
    run_id: str,
    chdir: Path | None = None,
) -> str:
    """Render a wrapper script that submits stages in dependency order.

    Each stage depends on the previous one via ``--dependency=afterok``.
    """
    lines = [
        "#!/usr/bin/env bash",
        "# Submit stages in dependency order.",
        "set -euo pipefail",
        "",
    ]
    prev_job_var = ""
    for i, stage in enumerate(stages):
        job_var = f"JOB_{stage.upper().replace('-', '_')}"
        dep_flag = f" --dependency=afterok:${{{prev_job_var}}}" if prev_job_var else ""
        lines.append(f"echo \"Submitting {stage}...\"")
        lines.append(f"{job_var}=$({sbatch_command} --job-name={run_id}-{stage}{dep_flag} inputs/submit.slurm)")
        lines.append(f'echo "  {stage}: ${{{job_var}}}")')
        lines.append("")
        prev_job_var = job_var
    return "\n".join(lines) + "\n"