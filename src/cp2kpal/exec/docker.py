from __future__ import annotations

import subprocess
from pathlib import Path

from ..config.models import DockerSettings


class DockerRunError(RuntimeError):
    def __init__(self, returncode: int, stderr: str) -> None:
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(f"Docker exited with code {returncode}")


def run_docker_cp2k(
    stage_dir: Path,
    docker: DockerSettings,
    *,
    input_path: str = "inputs/cp2k.inp",
    output_path: str = "outputs/cp2k.out",
    stream: bool = True,
) -> int:
    (stage_dir / "outputs").mkdir(parents=True, exist_ok=True)
    (stage_dir / "logs").mkdir(parents=True, exist_ok=True)
    cmd = ["docker", "run", "--rm"]
    for key, value in docker.env.items():
        cmd.extend(["--env", f"{key}={value}"])
    cmd.extend(docker.extra_args)
    cmd.extend(["--volume", f"{stage_dir.resolve()}:{docker.workdir}", "--workdir", docker.workdir])
    cmd.extend([docker.image, docker.executable, "-i", input_path, "-o", output_path])
    if stream:
        return subprocess.run(cmd, check=False).returncode
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise DockerRunError(proc.returncode, proc.stderr)
    return proc.returncode
