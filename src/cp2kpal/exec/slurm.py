from __future__ import annotations

import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from ..config.models import SlurmSettings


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
    if settings.modules:
        if settings.module_init_script:
            lines.extend(
                [
                    f"if ! type module >/dev/null 2>&1 && [ -f {settings.module_init_script} ]; then",
                    f"  . {settings.module_init_script}",
                    "fi",
                ]
            )
        for module in settings.modules:
            lines.append(f"module load {module}")
        lines.append("")
    for key, value in (extra_env or {}).items():
        lines.append(f"export {key}={value}")
    if extra_env:
        lines.append("")
    if pre_commands:
        lines.extend(pre_commands)
        lines.append("")
    lines.append(command)
    return "\n".join(lines) + "\n"


def write_sbatch(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def submit_sbatch(script_path: Path, *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["sbatch", str(script_path)],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def command_available(name: str) -> bool:
    return shutil.which(name) is not None


def slurm_available() -> bool:
    return command_available("squeue") and command_available("sacct")


def validate_slurm_settings(settings: object) -> list[str]:
    findings: list[str] = []
    partition = getattr(settings, "partition", None)
    cpus_per_task = getattr(settings, "cpus_per_task", None)
    memory_gb = getattr(settings, "memory_gb", None)
    account = getattr(settings, "account", None)
    if not partition:
        findings.append("slurm.partition is required for submission")
    if not isinstance(cpus_per_task, int) or cpus_per_task <= 0:
        findings.append("slurm.cpus_per_task must be positive")
    if not isinstance(memory_gb, int) or memory_gb <= 0:
        findings.append("slurm.memory_gb must be positive")
    if account is None:
        findings.append("slurm.account is not set; cluster policy may require it")
    return findings


def parse_sacct(text: str) -> dict[str, str]:
    states: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.lower().startswith("jobid"):
            continue
        parts = stripped.split()
        if len(parts) >= 2:
            states[parts[0]] = parts[1]
    return states


def sacct_status() -> dict[str, str]:
    if not command_available("sacct"):
        return {}
    output = subprocess.run(
        ["sacct", "--format=JobID,State", "--noheader"],
        capture_output=True,
        text=True,
        check=False,
    )
    return parse_sacct(output.stdout)


def checked_at() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")
