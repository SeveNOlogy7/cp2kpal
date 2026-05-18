from __future__ import annotations

import subprocess
from pathlib import Path

from ..config.models import Cp2kSettings


class LocalRunError(RuntimeError):
    def __init__(self, returncode: int, stderr: str) -> None:
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(f"Local CP2K command exited with code {returncode}")


def run_local_cp2k(
    stage_dir: Path,
    settings: Cp2kSettings | None = None,
    *,
    command: list[str] | None = None,
    stream: bool = True,
) -> int:
    cp2k = settings or Cp2kSettings()
    (stage_dir / cp2k.output_path).parent.mkdir(parents=True, exist_ok=True)
    cmd = command or [cp2k.command, "-i", cp2k.input_path.as_posix(), "-o", cp2k.output_path.as_posix()]
    if stream:
        return subprocess.run(cmd, cwd=stage_dir, check=False).returncode
    proc = subprocess.run(cmd, cwd=stage_dir, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise LocalRunError(proc.returncode, proc.stderr)
    return proc.returncode
