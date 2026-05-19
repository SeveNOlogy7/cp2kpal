from __future__ import annotations

import hashlib
import re
from pathlib import Path

import yaml

PROTECTED_NAMES = {
    "cp2k.out",
    "stage.yaml",
    "restart_record.yaml",
    "slurm.out",
    "slurm.err",
    "cp2kpal.yaml",
}


class WorkdirError(RuntimeError):
    def __init__(self, code: str, message: str, path: Path | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.path = path


def stable_slug(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return slug or "item"


def short_hash(text: str, length: int = 10) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:length]


def run_dir(work_dir: Path, run_id: str) -> Path:
    return work_dir / run_id


def stage_dir(work_dir: Path, run_id: str, stage: str) -> Path:
    return run_dir(work_dir, run_id) / stage


def inputs_dir(stage_path: Path) -> Path:
    return stage_path / "inputs"


def outputs_dir(stage_path: Path) -> Path:
    return stage_path / "outputs"


def logs_dir(stage_path: Path) -> Path:
    return stage_path / "logs"


def create_stage_dirs(stage_path: Path, *, extra_dirs: tuple[str, ...] = ()) -> dict[str, Path]:
    dirs = {
        "stage": stage_path,
        "inputs": inputs_dir(stage_path),
        "outputs": outputs_dir(stage_path),
        "logs": logs_dir(stage_path),
    }
    for name in extra_dirs:
        dirs[name] = stage_path / name
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def has_protected_artifacts(path: Path, protected_names: set[str] | None = None) -> bool:
    names = protected_names if protected_names is not None else PROTECTED_NAMES
    if not path.exists():
        return False
    return any(child.name in names for child in path.rglob("*") if child.is_file())


def write_run_manifest(run_dir: Path, *, run_id: str, config_path: str, project_name: str, **extra: str) -> Path:
    """Write cp2kpal.yaml manifest in the run directory.

    Records run metadata: run_id, config source, project name, and any extra fields.
    Returns the path to the written manifest.
    """
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "run_id": run_id,
        "config_path": config_path,
        "project_name": project_name,
        **extra,
    }
    manifest_path = run_dir / "cp2kpal.yaml"
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    return manifest_path
