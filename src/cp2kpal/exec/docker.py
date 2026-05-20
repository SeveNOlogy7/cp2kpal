"""Run CP2K calculations inside a Docker container."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..config.models import DockerSettings


class DockerRunError(RuntimeError):
    """Raised when the Docker process exits with a non-zero code."""

    def __init__(self, returncode: int, stderr: str) -> None:
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(f"Docker exited with code {returncode}")


def cleanup_stage_artifacts(stage_dir: Path, project_name: str = "cp2k") -> None:
    """Remove stage-root files that CP2K appends to across reruns."""
    for pattern in (
        f"{project_name}.bs",
        f"{project_name}-RESTART.kp",
        f"{project_name}*.restart",
        f"{project_name}-pos*.xyz",
        "fort.6",
    ):
        for artifact in stage_dir.glob(pattern):
            if artifact.exists():
                artifact.unlink()


def run_cp2k(
    stage_dir: Path,
    docker: DockerSettings,
    *,
    input_path: str = "inputs/cp2k.inp",
    output_path: str = "outputs/cp2k.out",
    stream: bool = True,
    project_name: str = "cp2k",
) -> int:
    """Run a CP2K calculation inside Docker for a single stage directory.

    The stage directory is mounted read-write at *docker.workdir* (default
    ``/workdir``). CP2K reads ``inputs/cp2k.inp`` and writes
    ``outputs/cp2k.out``, mirroring the SLURM layout.

    Parameters
    ----------
    stage_dir:
        Absolute path to the stage directory (contains ``inputs/`` and
        ``outputs/``).
    docker:
        Docker settings from config.
    input_path, output_path:
        Relative paths inside the container.
    stream:
        If True, pipe container stdout/stderr to the current process in
        real time.  If False, capture and return silently.
    project_name:
        Used for artifact glob patterns in cleanup.

    Returns
    -------
    Return code from the Docker process (0 = success).

    Raises
    ------
    DockerRunError
        If the process exits non-zero and *stream* is False.
    """
    (stage_dir / "outputs").mkdir(parents=True, exist_ok=True)
    (stage_dir / "logs").mkdir(parents=True, exist_ok=True)
    cleanup_stage_artifacts(stage_dir, project_name)

    host_path = str(stage_dir.resolve())
    cmd: list[str] = [
        "docker", "run", "--rm",
        "--volume", f"{host_path}:{docker.workdir}",
        "--workdir", docker.workdir,
    ]
    for key, value in docker.env.items():
        cmd.extend(["--env", f"{key}={value}"])
    cmd.extend(docker.extra_args)
    cmd.extend([
        docker.image,
        "mpiexec", "-np", str(docker.ncpus),
        docker.executable,
        "-i", input_path,
        "-o", output_path,
    ])

    timeout = docker.timeout_seconds if docker.timeout_seconds > 0 else None

    if stream:
        proc = subprocess.Popen(cmd, stdout=sys.stdout, stderr=sys.stderr)
        proc.wait(timeout=timeout)
        return proc.returncode

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise DockerRunError(proc.returncode, proc.stderr)
    return proc.returncode