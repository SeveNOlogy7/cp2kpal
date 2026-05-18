from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class ProjectSettings(StrictModel):
    name: str = "cp2k-project"
    work_dir: Path = Path("work")
    dry_run: bool = True


class SlurmSettings(StrictModel):
    partition: str = "deimos_l"
    ntasks: int = 1
    cpus_per_task: int = 1
    memory_gb: int = 4
    walltime: str = "01:00:00"
    account: str | None = None
    modules: list[str] = Field(default_factory=list)
    module_init_script: str | None = "/etc/profile.d/modules.sh"
    mpiexec: str = "mpiexec"

    @field_validator("ntasks", "cpus_per_task", "memory_gb")
    @classmethod
    def positive_int(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("value must be positive")
        return value


class DockerSettings(StrictModel):
    image: str = "cp2k/cp2k:latest"
    executable: str = "cp2k.psmp"
    workdir: str = "/workdir"
    extra_args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)


class Cp2kSettings(StrictModel):
    command: str = "cp2k.psmp"
    input_path: Path = Path("inputs/cp2k.inp")
    output_path: Path = Path("outputs/cp2k.out")
