# cp2kpal — Reusable CP2K Workflow Infrastructure

**cp2kpal** is a Python library providing reusable infrastructure for running and managing
[CP2K](https://www.cp2k.org/) simulations across local, Docker, and Slurm-based HPC environments.

## Features

- **Configuration management**: YAML-based, pydantic-validated project settings
- **Execution backends**:
  - Local subprocess runner
  - Docker container runner
  - Slurm sbatch generator and job submission
- **Job tracking**: sacct-based status queries, job metadata syncing
- **Work directory management**: stage creation, artifact protection, slug/hash utilities
- **Provenance tracking**: git-based versioning, file hashing, stage metadata serialization
- **CLI output utilities**: structured error handling, table/json/csv output formatting

This package intentionally contains platform/workflow primitives only. Project-specific
science workflows, CP2K templates, and result parsers should remain in downstream projects.

## Installation

```bash
pip install cp2kpal
```

Or with uv:

```bash
uv add cp2kpal
```

## Quick Start

```python
from cp2kpal.config import ProjectSettings, load_config

config = load_config("config.yaml", ProjectSettings)
print(f"Project: {config.name}, working in {config.work_dir}")
```

Generate and submit a Slurm job:

```python
from cp2kpal.config import SlurmSettings
from cp2kpal.exec import render_sbatch, write_sbatch, submit_sbatch

settings = SlurmSettings(partition="deimos_l", ntasks=120, walltime="16:00:00")
script = render_sbatch(settings, job_name="cp2k-run", command="mpiexec -n 120 cp2k.psmp -i input.inp -o output.out")
script_path = write_sbatch(Path("logs/submit.sbatch"), script)
result = submit_sbatch(script_path)
```

## Modules

| Module | Description |
|--------|-------------|
| `cp2kpal.config` | Pydantic models and YAML config loader |
| `cp2kpal.exec`   | Execution backends: local, Docker, Slurm |
| `cp2kpal.storage` | Work directory layout, artifact protection |
| `cp2kpal.provenance` | Hashing, git versioning, stage metadata |
| `cp2kpal.cli`    | CLI output helpers (errors, tables, JSON, CSV) |

## Development

```bash
git clone https://github.com/YOUR_USER/cp2kpal.git
cd cp2kpal
uv sync --extra dev
uv run pytest
```

## License

MIT
