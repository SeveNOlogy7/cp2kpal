from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .models import Experiment, ResearchProject, RunInfo

# ── Constants ────────────────────────────────────────────────────────────────

RESEARCH_DIR_NAME = "research"
"""Default name of the top-level research directory."""

PROJECT_META_FILE = ".cp2kpal.yaml"
"""Metadata file inside each project directory."""

EXP_META_FILE = ".cp2kpal.yaml"
"""Metadata file inside each experiment directory."""

EXPS_DIR_NAME = "exps"
"""Directory inside a project that holds experiments."""

RUNS_DIR_NAME = "runs"
"""Directory inside an experiment that holds run results."""

ENV_RESEARCH_DIR = "CP2KPAL_RESEARCH_DIR"
"""Env var to override research root location."""

# ── Errors ───────────────────────────────────────────────────────────────────


class StoreError(RuntimeError):
    def __init__(self, code: str, message: str, path: Path | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.path = path


def _not_found(kind: str, name: str, path: Path | None = None) -> StoreError:
    return StoreError(
        "NOT_FOUND",
        f"{kind} '{name}' not found",
        path=path,
    )


def _already_exists(kind: str, name: str, path: Path | None = None) -> StoreError:
    return StoreError(
        "ALREADY_EXISTS",
        f"{kind} '{name}' already exists",
        path=path,
    )


# ── Research root discovery ──────────────────────────────────────────────────


def find_research_root(start: Path | None = None) -> Path:
    """Locate the research root directory.

    Resolution order:
        1. ``CP2KPAL_RESEARCH_DIR`` environment variable
        2. Walk up from *start* (or CWD) looking for ``research/``
        3. ``<project_root>/research/`` (where project_root has ``.git`` or ``pyproject.toml``)

    Raises ``StoreError`` if none found or the path does not exist.
    """
    # 1. Env var
    env_val = os.environ.get(ENV_RESEARCH_DIR)
    if env_val:
        candidate = Path(env_val).resolve()
        if candidate.is_dir():
            return candidate
        raise StoreError(
            "RESEARCH_DIR_NOT_FOUND",
            f"$CP2KPAL_RESEARCH_DIR points to '{env_val}' which is not a directory",
            path=candidate,
        )

    # 2. Walk up from start/CWD
    start = (start or Path.cwd()).resolve()
    for ancestor in [start] + list(start.parents):
        candidate = ancestor / RESEARCH_DIR_NAME
        if candidate.is_dir():
            return candidate

    # 3. Try <project_root>/research/ (look for .git or pyproject.toml)
    for ancestor in [start] + list(start.parents):
        if (ancestor / ".git").is_dir() or (ancestor / "pyproject.toml").is_file():
            candidate = ancestor / RESEARCH_DIR_NAME
            if candidate.is_dir():
                return candidate
            # Create it?
            raise StoreError(
                "RESEARCH_DIR_NOT_FOUND",
                f"Project root {ancestor} has no research/ directory. "
                f"Create one with: cp2kpal research create <name>",
                path=candidate,
            )

    raise StoreError(
        "RESEARCH_DIR_NOT_FOUND",
        f"No research/ directory found from {start}. "
        f"Set ${ENV_RESEARCH_DIR} or create a research/ directory.",
    )


def _ensure_research_root(start: Path | None = None) -> Path:
    """Like ``find_research_root`` but creates ``research/`` at project root if missing."""
    env_val = os.environ.get(ENV_RESEARCH_DIR)
    if env_val:
        candidate = Path(env_val).resolve()
        candidate.mkdir(parents=True, exist_ok=True)
        return candidate

    start = (start or Path.cwd()).resolve()
    for ancestor in [start] + list(start.parents):
        candidate = ancestor / RESEARCH_DIR_NAME
        if candidate.is_dir():
            return candidate
        if (ancestor / ".git").is_dir() or (ancestor / "pyproject.toml").is_file():
            candidate.mkdir(parents=True, exist_ok=True)
            _init_gitignore(candidate)
            return candidate

    # Last resort: ./research/
    candidate = start / RESEARCH_DIR_NAME
    candidate.mkdir(parents=True, exist_ok=True)
    return candidate


def _init_gitignore(research_root: Path) -> None:
    """Write default ``.gitignore`` patterns for a research root.

    Uses plain text (not YAML) since ``.gitignore`` is a git-format file.
    """
    path = research_root / ".gitignore"
    content = (
        "# Research project run data (large binary files, HPC downloads)\n"
        "*/exps/*/runs/\n"
        "\n"
        "# Analysis outputs (generated plots, cached data)\n"
        "*/analysis/outputs/\n"
    )
    path.write_text(content, encoding="utf-8")


# ── YAML helpers ─────────────────────────────────────────────────────────────


def _read_yaml(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _write_yaml(path: Path, data: object) -> None:
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, sort_keys=False, default_flow_style=False)


# ── Project CRUD ─────────────────────────────────────────────────────────────


def list_projects(root: Path | None = None) -> list[ResearchProject]:
    """List all research projects."""
    root = root or find_research_root()
    projects: list[ResearchProject] = []
    for entry in sorted(root.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        meta = entry / PROJECT_META_FILE
        if meta.is_file():
            data = _read_yaml(meta)
            projects.append(ResearchProject(**data))
    return projects


def create_project(
    root: Path | None = None,
    name: str = "",
    description: str = "",
) -> ResearchProject:
    """Create a new research project directory with metadata."""
    root = root or _ensure_research_root()
    if not name:
        raise StoreError("INVALID_NAME", "Project name must not be empty")
    project_dir = root / name
    if project_dir.exists():
        raise _already_exists("Project", name, path=project_dir)

    project = ResearchProject(name=name, description=description)
    project_dir.mkdir(parents=True, exist_ok=False)
    (project_dir / EXPS_DIR_NAME).mkdir(exist_ok=True)

    _write_yaml(project_dir / PROJECT_META_FILE, project.model_dump())
    return project


def get_project(root: Path | None = None, name: str = "") -> ResearchProject:
    """Get a single project by name."""
    root = root or find_research_root()
    project_dir = root / name
    meta = project_dir / PROJECT_META_FILE
    if not meta.is_file():
        raise _not_found("Project", name, path=project_dir)
    return ResearchProject(**_read_yaml(meta))


def remove_project(
    root: Path | None = None,
    name: str = "",
    *,
    force: bool = False,
) -> None:
    """Remove a project and all its experiments/runs."""
    root = root or find_research_root()
    project_dir = root / name
    if not project_dir.is_dir():
        raise _not_found("Project", name, path=project_dir)
    if force:
        shutil.rmtree(project_dir)
    else:
        project_dir.rmdir()  # raises if non-empty


# ── Experiment CRUD ──────────────────────────────────────────────────────────


def _project_dir(root: Path, project_name: str) -> Path:
    return root / project_name


def _exps_dir(root: Path, project_name: str) -> Path:
    return _project_dir(root, project_name) / EXPS_DIR_NAME


def _exp_dir(root: Path, project_name: str, exp_name: str) -> Path:
    return _exps_dir(root, project_name) / exp_name


def _exp_meta_path(root: Path, project_name: str, exp_name: str) -> Path:
    return _exp_dir(root, project_name, exp_name) / EXP_META_FILE


def list_experiments(
    root: Path | None = None,
    project_name: str = "",
) -> list[Experiment]:
    """List all experiments within a project."""
    root = root or find_research_root()
    exps_dir = _exps_dir(root, project_name)
    if not exps_dir.is_dir():
        raise _not_found("Project", project_name, path=exps_dir)

    experiments: list[Experiment] = []
    for entry in sorted(exps_dir.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        meta = entry / EXP_META_FILE
        if meta.is_file():
            data = _read_yaml(meta)
            experiments.append(Experiment(**data))
    return experiments


def create_experiment(
    root: Path | None = None,
    project_name: str = "",
    name: str = "",
    description: str = "",
    tags: dict[str, str] | None = None,
) -> Experiment:
    """Create a new experiment within a project."""
    root = root or _ensure_research_root()
    if not name:
        raise StoreError("INVALID_NAME", "Experiment name must not be empty")
    exp_path = _exp_dir(root, project_name, name)
    if exp_path.exists():
        raise _already_exists("Experiment", name, path=exp_path)

    experiment = Experiment(
        name=name,
        description=description,
        tags=tags or {},
    )
    exp_path.mkdir(parents=True, exist_ok=False)
    (exp_path / RUNS_DIR_NAME).mkdir(exist_ok=True)

    _write_yaml(_exp_meta_path(root, project_name, name), experiment.model_dump())
    return experiment


def get_experiment(
    root: Path | None = None,
    project_name: str = "",
    exp_name: str = "",
) -> Experiment:
    """Get a single experiment by name."""
    root = root or find_research_root()
    meta = _exp_meta_path(root, project_name, exp_name)
    if not meta.is_file():
        raise _not_found("Experiment", f"{project_name}/{exp_name}", path=meta)
    return Experiment(**_read_yaml(meta))


def remove_experiment(
    root: Path | None = None,
    project_name: str = "",
    exp_name: str = "",
    *,
    force: bool = False,
) -> None:
    """Remove an experiment directory."""
    root = root or find_research_root()
    exp_path = _exp_dir(root, project_name, exp_name)
    if not exp_path.is_dir():
        raise _not_found("Experiment", f"{project_name}/{exp_name}", path=exp_path)
    if force:
        shutil.rmtree(exp_path)
    else:
        exp_path.rmdir()


# ── Run CRUD ─────────────────────────────────────────────────────────────────


def _runs_dir(root: Path, project_name: str, exp_name: str) -> Path:
    return _exp_dir(root, project_name, exp_name) / RUNS_DIR_NAME


def list_runs(
    root: Path | None = None,
    project_name: str = "",
    exp_name: str = "",
) -> list[RunInfo]:
    """List all run directories within an experiment."""
    root = root or find_research_root()
    runs_path = _runs_dir(root, project_name, exp_name)
    if not runs_path.is_dir():
        raise _not_found(
            "Experiment", f"{project_name}/{exp_name}", path=runs_path
        )

    runs: list[RunInfo] = []
    for entry in sorted(runs_path.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        meta_file = entry / ".cp2kpal.yaml"
        if meta_file.is_file():
            data = _read_yaml(meta_file)
            runs.append(
                RunInfo(
                    **data,
                )
            )
        else:
            # directory exists but no metadata — still report it
            runs.append(
                RunInfo(
                    run_id=entry.name,
                    path=str(entry),
                    experiment_path=str(entry.parent),
                )
            )
    return runs


def create_run(
    root: Path | None = None,
    project_name: str = "",
    exp_name: str = "",
    run_id: str = "",
    description: str = "",
    source: str = "",
) -> RunInfo:
    """Create an empty run directory."""
    root = root or _ensure_research_root()
    if not run_id:
        raise StoreError("INVALID_NAME", "Run ID must not be empty")
    runs_path = _runs_dir(root, project_name, exp_name)
    run_path = runs_path / run_id
    if run_path.exists():
        raise _already_exists("Run", run_id, path=run_path)

    run_path.mkdir(parents=True, exist_ok=False)
    info = RunInfo(
        run_id=run_id,
        description=description,
        created_at=datetime.now(timezone.utc).isoformat(),
        source=source,
        path=str(run_path),
        experiment_path=str(run_path.parent),
    )
    _write_yaml(run_path / ".cp2kpal.yaml", info.model_dump())
    return info


def get_run(
    root: Path | None = None,
    project_name: str = "",
    exp_name: str = "",
    run_id: str = "",
) -> RunInfo:
    """Get a single run by ID."""
    root = root or find_research_root()
    runs_path = _runs_dir(root, project_name, exp_name)
    run_path = runs_path / run_id
    if not run_path.is_dir():
        raise _not_found("Run", f"{project_name}/{exp_name}/{run_id}", path=run_path)
    meta_file = run_path / ".cp2kpal.yaml"
    if meta_file.is_file():
        data = _read_yaml(meta_file)
        return RunInfo(**data)
    return RunInfo(
        run_id=run_id,
        path=str(run_path),
        experiment_path=str(run_path.parent),
    )


def import_hpc_run(
    root: Path | None = None,
    project_name: str = "",
    exp_name: str = "",
    source_path: Path = Path("."),
    run_id: str | None = None,
) -> RunInfo:
    """Import data from an HPC download directory into a new run.

    *source_path* is copied (recursively) into the experiment's ``runs/``
    directory. If *run_id* is omitted, the source directory name is used.
    """
    root = root or _ensure_research_root()
    src = source_path.resolve()
    if not src.is_dir():
        raise StoreError("SOURCE_NOT_FOUND", f"Source path not found", path=src)

    rid = run_id or src.name
    runs_path = _runs_dir(root, project_name, exp_name)
    dst = runs_path / rid
    if dst.exists():
        raise _already_exists("Run", rid, path=dst)

    runs_path.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dst)

    info = RunInfo(
        run_id=rid,
        description=f"Imported from {src}",
        created_at=datetime.now(timezone.utc).isoformat(),
        source="hpc_import",
        path=str(dst),
        experiment_path=str(dst.parent),
    )
    _write_yaml(dst / ".cp2kpal.yaml", info.model_dump())
    return info


def remove_run(
    root: Path | None = None,
    project_name: str = "",
    exp_name: str = "",
    run_id: str = "",
    *,
    force: bool = False,
) -> None:
    """Remove a run directory."""
    root = root or find_research_root()
    runs_path = _runs_dir(root, project_name, exp_name)
    run_path = runs_path / run_id
    if not run_path.is_dir():
        raise _not_found("Run", f"{project_name}/{exp_name}/{run_id}", path=run_path)
    if force:
        shutil.rmtree(run_path)
    else:
        run_path.rmdir()
