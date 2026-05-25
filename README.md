# cp2kpal — Reusable CP2K Workflow Infrastructure

**cp2kpal** is a Python library **and** CLI for managing [CP2K](https://www.cp2k.org/)
simulations across local, Docker, and Slurm-based HPC environments — including
remote clusters accessed via SSH.

It provides reusable infrastructure for configuration, execution, provenance
tracking, and research project organization, with the science-specific workflows
kept in downstream projects.

## Features

- **Research management** — Organize work into projects, experiments, and runs
  via filesystem-backed CRUD (`cp2kpal research ...`)
- **Configuration management** — Pydantic-validated YAML configs with strict
  schema enforcement (`SlurmSettings`, `DockerSettings`, `Cp2kSettings`)
- **Execution backends** — Local subprocess, Docker container, and Slurm sbatch
  generation with local or remote submission
- **Remote HPC sync** — `tar+ssh`-based `sync_run_to_remote` /
  `sync_run_from_remote` to move run directories between a local workstation and
  a remote cluster without shared filesystem
- **Remote submission** — SSH+SCP-based remote `sbatch` submission (no cp2kpal
  installation needed on the cluster)
- **Job tracking** — `sacct`-based status queries and job metadata syncing
- **Dependency chaining** — `render_wrapper_script` for multi-stage workflows
  (e.g. pristine_opt → initial_opt → final_opt → neb)
- **Work directory management** — Stage creation, artifact protection, slug/hash
  utilities
- **Provenance tracking** — Git-based versioning, file hashing, stage metadata
  serialization
- **CLI output utilities** — Structured error handling, table/JSON/CSV output
  formatting

## Installation

```bash
pip install cp2kpal
```

Or with uv (recommended):

```bash
uv add cp2kpal
```

> Requires Python **≥3.11, <3.12**.

## Table of Contents

- [Quick Start — Python API](#quick-start--python-api)
- [Quick Start — CLI (Research Management)](#quick-start--cli-research-management)
- [HPC Workflow (Remote Cluster)](#hpc-workflow-remote-cluster)
  - [SSH Configuration](#ssh-configuration)
  - [Sync Run to Remote](#sync-run-to-remote)
  - [Submit via SSH](#submit-via-ssh)
  - [Sync Back Results](#sync-back-results)
  - [End-to-End Example](#end-to-end-example)
- [CLI Reference](#cli-reference)
  - [submit](#submit)
  - [sync-run](#sync-run)
  - [sync-back](#sync-back)
  - [research](#research)
- [Python API Reference](#python-api-reference)
  - [Config Models](#config-models)
  - [Execution Backends](#execution-backends)
  - [Remote Sync](#remote-sync)
  - [Slurm Utilities](#slurm-utilities)
- [Modules](#modules)
- [Development](#development)
- [Design Philosophy](#design-philosophy)
- [License](#license)

---

## Quick Start — Python API

### Load a config and prepare a work directory

```python
from pathlib import Path
from cp2kpal.config import ProjectSettings, load_config, create_stage_dirs

config = load_config("config.yaml", ProjectSettings)
dirs = create_stage_dirs(config.work_dir / "run_001" / "scf")
print(f"Inputs: {dirs['inputs']}")
print(f"Logs:  {dirs['logs']}")
```

### Generate and submit a Slurm job (local)

```python
from cp2kpal.config import SlurmSettings
from cp2kpal.exec import render_sbatch, write_sbatch, submit_sbatch

settings = SlurmSettings(partition="deimos_l", ntasks=120, walltime="16:00:00")
script = render_sbatch(
    settings,
    job_name="cp2k-run",
    command="mpiexec -n 120 cp2k.psmp -i input.inp -o output.out",
)
script_path = write_sbatch(Path("logs/submit.sbatch"), script)
result = submit_sbatch(script_path)
```

### Run a local CP2K process

```python
from cp2kpal.exec import run_local_cp2k
from cp2kpal.config import Cp2kSettings

returncode = run_local_cp2k(
    stage_dir=Path("work/run_001"),
    settings=Cp2kSettings(command="cp2k.psmp"),
)
```

### Run CP2K in Docker

```python
from cp2kpal.exec import run_cp2k as run_docker_cp2k
from cp2kpal.config import DockerSettings

returncode = run_docker_cp2k(
    stage_dir=Path("work/run_001"),
    docker=DockerSettings(
        image="cp2k/cp2k:2025.1",
        ncpus=8,
    ),
)
```

### Sync a run directory to a remote HPC cluster

```python
from cp2kpal.exec import sync_run_to_remote

sync_run_to_remote(
    local_run_dir=Path("/local/path/to/runs/run_abc123"),
    remote_host="login.cluster.edu",
    remote_root="/home/user/cp2kpal/runs",
)
```

### Submit a sbatch script on a remote cluster via SSH

```python
from cp2kpal.exec.slurm import render_sbatch, write_sbatch
from cp2kpal.config import SlurmSettings
import subprocess

settings = SlurmSettings(partition="deimos_l", ntasks=120, walltime="16:00:00")
script = render_sbatch(settings, job_name="cp2k-run", command="mpiexec -n 120 cp2k.psmp -i inputs/cp2k.inp -o outputs/cp2k.out")

stage_dir = Path("/local/path/to/runs/run_abc123/pristine_opt_attempt1")
script_path = write_sbatch(stage_dir / "logs" / "submit.sbatch", script)

# Upload + submit via scp+ssh
subprocess.run(["scp", str(script_path), "login.cluster.edu:/remote/path/pristine_opt_attempt1/logs/submit.sbatch"], check=False)
result = subprocess.run(["ssh", "login.cluster.edu", "cd /remote/path/pristine_opt_attempt1 && sbatch logs/submit.sbatch"], capture_output=True, text=True, check=False)
print(f"Submitted job: {result.stdout.strip()}")
```

### Sync results back from remote HPC

```python
from cp2kpal.exec import sync_run_from_remote

sync_run_from_remote(
    local_run_dir=Path("/local/path/to/runs/run_abc123"),
    remote_host="login.cluster.edu",
    remote_root="/home/user/cp2kpal/runs",
    patterns=["*/outputs/", "*/logs/", "*/metadata/"],
)
```

### Track job status via sacct

```python
from cp2kpal.exec import sacct_status

state = sacct_status("123456")
print(f"Job state: {state}")
```

---

## Quick Start — CLI (Research Management)

cp2kpal provides a CLI for organizing computational work into a hierarchical
structure:

```
research/
└── <project>/
    ├── .cp2kpal.yaml          # Project metadata
    ├── analysis/              # Analysis code and outputs
    │   └── outputs/           # Generated figures (git-ignored)
    └── exps/
        └── <experiment>/
            ├── .cp2kpal.yaml  # Experiment metadata (incl. tags)
            ├── config.yaml    # Experiment-specific config
            └── runs/           # Run results (git-ignored)
                └── run_xxx/   # Pipeline outputs
```

### Projects

```bash
# List all projects
cp2kpal research list

# Create a new project
cp2kpal research create my_project --description "My research project"

# Show project details (including experiments and run counts)
cp2kpal research show my_project

# Delete a project (--force for non-empty)
cp2kpal research delete my_project --force
```

### Experiments

```bash
# List experiments in a project
cp2kpal research exp list my_project

# Create an experiment with tags
cp2kpal research exp create my_project exp_001 \
    --description "Initial calculation" \
    --tag "angle=21.7868" --tag "method=CI-NEB"

# Show experiment details
cp2kpal research exp show my_project exp_001

# Delete an experiment
cp2kpal research exp delete my_project exp_001 --force
```

### Runs

```bash
# List runs in an experiment
cp2kpal research run list my_project exp_001

# Create an empty run directory
cp2kpal research run create my_project exp_001 my_run \
    --description "Test run" --source "manual"

# Import HPC download as a new run (copies data)
cp2kpal research run import my_project exp_001 /path/to/hpc/output \
    --run-id job_5361556

# Show run details
cp2kpal research run show my_project exp_001 job_5361556

# Delete a run
cp2kpal research run delete my_project exp_001 my_run --force
```

By default, cp2kpal auto-detects a `research/` directory by walking up from the
current working directory (looking for a parent with `.git` or `pyproject.toml`).
Override with `$CP2KPAL_RESEARCH_DIR` or `--research-dir`.

---

## HPC Workflow (Remote Cluster)

cp2kpal supports a "local prepare + remote compute" workflow where you prepare
run directories on your workstation, transfer them to a cluster that has no
shared filesystem with your workstation, submit jobs via SSH, and fetch results
back.

### SSH Configuration

Add the cluster login node to your `~/.ssh/config`:

```
Host mycluster
    HostName login.cluster.edu
    User myusername
    Port 2222
    IdentityFile ~/.ssh/id_ed25519
```

Test access:

```bash
ssh mycluster "hostname && which sbatch"
```

If `sbatch` is only available on a separate login node, you can chain via
`ProxyJump`:

```
Host mycluster
    HostName ssh-gateway.cluster.edu
    User myusername
    Port 2222

Host mycluster_compute
    HostName login.mycluster.edu
    User myusername
    ProxyJump mycluster
```

### Sync Run to Remote

Transfer a prepared run directory to the cluster via `tar+ssh` (no intermediate
disk writes):

```bash
cp2kpal sync-run ./runs/run_abc123 \
    --remote-host mycluster \
    --remote-root "/HOME/myusername/cp2kpal/runs" \
    --execute
```

This creates `remote:/HOME/myusername/cp2kpal/runs/run_abc123/` with the full
contents of the local run directory.

> **`--dry-run` (default)**: prints the tar+ssh command without executing.
> Pass `--execute` to actually transfer.

### Submit via SSH

Submit a stage to Slurm on the remote cluster.  The script is rendered **without
Windows paths** (uses `$SLURM_SUBMIT_DIR`), uploaded via SCP, then `sbatch` is
executed over SSH:

```bash
cp2kpal submit ./runs/run_abc123/pristine_opt_attempt1 \
    --cmd "mpiexec -n 120 cp2k.psmp -i inputs/cp2k.inp -o outputs/cp2k.out" \
    --partition deimos_l \
    --ntasks 120 \
    --mem 64 \
    --walltime "16:00:00" \
    --module "cp2k/2025.1-gcc-9.5.0-mpich-3.4.3-ch4" \
    --remote-host mycluster \
    --remote-dir "/HOME/myusername/cp2kpal/runs/run_abc123/pristine_opt_attempt1" \
    --submit
```

**Flags explained:**

| Flag | Description |
|------|-------------|
| `--remote-host` | SSH host alias for the cluster login node |
| `--remote-dir` | **Full remote path** to the stage attempt directory |
| `--submit` | Actually submit (omit for dry-run / script-only) |
| `--module` | Repeatable: module load directives in the sbatch script |
| `--pre-cmd` | Repeatable: commands before the main command (e.g. `cp2k --version`) |
| `-J` / `--job-name` | Slurm job name (defaults to stage dir name) |

### Sync Back Results

After the job completes, fetch outputs, logs, and metadata back to the local run
directory:

```bash
cp2kpal sync-back ./runs/run_abc123 \
    --remote-host mycluster \
    --remote-root "/HOME/myusername/cp2kpal/runs" \
    --execute
```

By default, only `*/outputs/`, `*/logs/`, and `*/metadata/` are synced back.
Override with `--pattern` (repeatable, glob patterns relative to run dir):

```bash
cp2kpal sync-back ./runs/run_abc123 \
    --remote-host mycluster \
    --remote-root "/HOME/myusername/cp2kpal/runs" \
    --pattern "*/outputs/*" \
    --pattern "*/logs/*.out" \
    --execute
```

### End-to-End Example

```bash
# 1. Prepare locally (downstream project, e.g. tbg-proton)
uv run tbg-proton prepare inputs --config config.yaml

# 2. Transfer the run directory
cp2kpal sync-run ./runs/run_abc123 \
    --remote-host mycluster --remote-root "/HOME/user/cp2kpal/runs" \
    --execute

# 3. Submit the pristine_opt stage on the remote
cp2kpal submit ./runs/run_abc123/pristine_opt_attempt1 \
    --cmd "mpiexec -n 120 cp2k.psmp -i inputs/cp2k.inp -o outputs/cp2k.out" \
    --partition deimos_l --ntasks 120 --walltime "04:00:00" \
    --module "cp2k/2025.1" \
    --remote-host mycluster \
    --remote-dir "/HOME/user/cp2kpal/runs/run_abc123/pristine_opt_attempt1" \
    --submit

# 4. Check job status (SSH to cluster and run sacct)
ssh mycluster "sacct -j 123456 --format=State"

# 5. Sync results back
cp2kpal sync-back ./runs/run_abc123 \
    --remote-host mycluster --remote-root "/HOME/user/cp2kpal/runs" \
    --execute

# 6. Parse locally
uv run tbg-proton parse --config config.yaml
```

---

## CLI Reference

### `submit`

Render an sbatch script and optionally submit it to Slurm.

```bash
cp2kpal submit <stage-dir> \
    --cmd "mpiexec -n <N> cp2k.psmp -i inputs/cp2k.inp -o outputs/cp2k.out" \
    [--partition deimos_l] [--ntasks 120] [--cpus-per-task 1] [--mem 64] \
    [--walltime "04:00:00"] [--account <account>] \
    [--module "cp2k/2025.1"] [--pre-cmd "echo ready"] \
    [--chdir <path>] \
    [--submit] \
    [--remote-host <host>] [--remote-dir <path>]
```

**Local submission** (--submit without --remote-host): calls `sbatch` directly.
**Remote submission** (--submit --remote-host --remote-dir):
1. Renders sbatch without Windows paths (uses `$SLURM_SUBMIT_DIR`)
2. Checks remote `logs/` for conflicts
3. Creates remote `logs/` directory
4. Uploads the sbatch script via SCP
5. SSHs in and runs `sbatch`

### `sync-run`

Copy a prepared run directory to a remote HPC cluster via tar+ssh.

```bash
cp2kpal sync-run <run-dir> \
    --remote-host <host> \
    --remote-root "/remote/path/runs" \
    [--dry-run/--execute]
```

### `sync-back`

Sync outputs/logs/metadata from remote HPC back to a local run directory.

```bash
cp2kpal sync-back <run-dir> \
    --remote-host <host> \
    --remote-root "/remote/path/runs" \
    [--pattern "*/outputs/*"] [--pattern "*/logs/*"] \
    [--dry-run/--execute]
```

### `research`

Research project/experiment/run CRUD commands. See
[Quick Start — CLI (Research Management)](#quick-start--cli-research-management)
for detailed usage.

---

## Python API Reference

### Config Models

| Class | Description |
|-------|-------------|
| `ProjectSettings` | Top-level project: `name`, `work_dir`, `dry_run` |
| `SlurmSettings` | Slurm cluster: `partition`, `ntasks`, `cpus_per_task`, `memory_gb`, `walltime`, `account`, `modules`, `module_init_script`, `mpi_launcher`, `extra_env`, `stage_mpirun_np` |
| `DockerSettings` | Docker container: `image`, `executable`, `ncpus`, `workdir`, `timeout_seconds`, `extra_args`, `env` |
| `Cp2kSettings` | CP2K runner: `command`, `input_path`, `output_path` |

All models inherit from `StrictModel` (Pydantic `extra="forbid"`) and enforce
positive integer validation on resource counts.

### Execution Backends

| Function | Module | Description |
|----------|--------|-------------|
| `run_local_cp2k(stage_dir, settings, command, stream)` | `cp2kpal.exec.local` | Run CP2K as a local subprocess. Returns returncode. |
| `run_cp2k(stage_dir, docker, ...)` | `cp2kpal.exec.docker` | Run CP2K inside a Docker container. Accepts `DockerSettings`. |
| `render_sbatch(settings, job_name, command, ...)` | `cp2kpal.exec.slurm` | Render an sbatch script string from `SlurmSettings`. |
| `write_sbatch(path, text)` | `cp2kpal.exec.slurm` | Write sbatch script to disk (Unix line endings). |
| `submit_sbatch(script_path, cwd)` | `cp2kpal.exec.slurm` | Submit an sbatch script via local `sbatch` command. Returns `CompletedProcess`. |
| `render_wrapper_script(stages, sbatch_command, run_id, chdir)` | `cp2kpal.exec.slurm` | Render a dependency-chained multi-stage wrapper script (`--dependency=afterok`). |

### Remote Sync

| Function | Module | Description |
|----------|--------|-------------|
| `sync_run_to_remote(local_run_dir, remote_host, remote_root, dry_run)` | `cp2kpal.exec.sync` | Stream a `tar` of the run directory to a remote host via SSH. |
| `sync_run_from_remote(local_run_dir, remote_host, remote_root, patterns, dry_run)` | `cp2kpal.exec.sync` | Fetch outputs from a remote host back to the local run directory via tar+ssh. |

**Transfer mechanism**: Both functions use `tar -cf -` piped through an SSH
process, avoiding intermediate disk I/O or temporary files. For
`sync_run_from_remote`, the remote tar is streamed to a local `tar -xf -`
process.

### Slurm Utilities

| Function | Description |
|----------|-------------|
| `sacct_status(job_id, cwd)` | Query a single job's state via `sacct`. Returns state string or `None`. |
| `checked_at()` | Returns current UTC timestamp string for status tracking. |
| `slurm_available()` | Check if `sbatch` is on `PATH`. |
| `command_available(name)` | Check if a shell command is on `PATH`. |
| `validate_slurm_settings(settings)` | Return list of warnings about Slurm settings. |
| `parse_sacct(output)` | Parse `sacct` tabular output into `list[dict]`. |

---

## Modules

| Module | Description |
|--------|-------------|
| `cp2kpal.config` | Pydantic-validated YAML config models (`ProjectSettings`, `SlurmSettings`, `DockerSettings`, `Cp2kSettings`) + `load_config`, `create_stage_dirs` |
| `cp2kpal.exec` | Execution backends: `local`, `docker`, `slurm` (render/write/submit), `sync` (remote HPC transfer) |
| `cp2kpal.storage` | Work directory layout: `create_stage_dirs`, `run_dir`, `stage_dir`, artifact protection |
| `cp2kpal.provenance` | Hashing (`file_hash`, `config_hash`), git version info (`git_sha`, `git_status`), stage metadata |
| `cp2kpal.research` | Research project/experiment/run CRUD via filesystem-backed store |
| `cp2kpal.cli` | CLI output helpers: `CliError`, `fail`, `print_data` (table/JSON/CSV) |
| `cp2kpal.analysis` | Analysis utilities including plotting helpers (`analysis.plots`) |

---

## Development

```bash
git clone <repo>
cd packages/cp2kpal
uv sync --extra dev
uv run pytest
```

Format and lint:

```bash
uv run ruff format src/
uv run ruff check src/
```

---

## Design Philosophy

- **Infrastructure, not science** — cp2kpal provides reusable primitives;
  domain-specific science, CP2K templates, and result parsers belong in
  downstream projects.
- **No shared filesystem required** — The sync backend uses `tar+ssh` to copy
  run directories to/from remote HPC clusters, supporting workstations and
  clusters without NFS.
- **Zero remote installation** — The remote submission flow uploads only the
  sbatch script via SCP; cp2kpal does **not** need to be installed on the
  cluster.
- **Filesystem-backed, no database** — The research management module stores
  metadata as YAML files in a standard directory layout, keeping things
  git-friendly and zero-dependency.
- **Single source of truth** — Downstream projects (e.g. `tbg-proton`) import
  `cp2kpal.*` directly rather than shelling out, ensuring consistent behavior.

## License

MIT
