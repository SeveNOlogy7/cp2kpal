"""cp2kpal submit – generate SLURM scripts, submit (local or remote via SSH), sync runs to remote."""

from __future__ import annotations

import shlex
import shutil
import subprocess
from pathlib import Path

import typer

from cp2kpal.cli.output import CliError, print_data
from cp2kpal.config.models import SlurmSettings
from cp2kpal.exec.slurm import render_sbatch, submit_sbatch, write_sbatch
from cp2kpal.exec.sync import sync_run_from_remote, sync_run_to_remote


def _ssh_run(host: str, cmd: str) -> subprocess.CompletedProcess[str]:
    """Run a command on a remote host via SSH."""
    return subprocess.run(
        ["ssh", host, cmd],
        capture_output=True, text=True, check=False,
    )


def _check_remote_conflict(host: str, path: str, what: str) -> None:
    """Fail if *path* already exists on *host*."""
    result = _ssh_run(host, f"test -e {shlex.quote(path)} && echo EXISTS || echo NOT_FOUND")
    if result.returncode == 0 and "EXISTS" in result.stdout:
        raise CliError(
            "REMOTE_DIR_CONFLICT",
            f"Remote {what} already exists: {host}:{path}",
            path=f"{host}:{path}",
            suggestion="Use a different run-id, or archive the remote directory first.",
        )


def register(main_app: typer.Typer) -> None:
    """Register submit and sync-run subcommands on the main app."""

    # ── submit ────────────────────────────────────────────────────────────

    @main_app.command("submit")
    def submit(
        stage_dir: Path = typer.Argument(..., help="Stage attempt directory (e.g. pristine_opt_attempt1)"),
        cmd: str = typer.Option(..., "--cmd", help="Command to run via Slurm"),
        job_name: str | None = typer.Option(None, "--job-name", "-J", help="Job name (defaults to stage dir name)"),
        partition: str = typer.Option("deimos_l", "--partition", "-p", help="Slurm partition"),
        ntasks: int = typer.Option(1, "--ntasks", "-n", help="Number of MPI tasks"),
        cpus_per_task: int = typer.Option(1, "--cpus-per-task", help="CPUs per task"),
        memory_gb: int = typer.Option(64, "--mem", help="Memory in GB"),
        walltime: str = typer.Option("04:00:00", "--walltime", "-t", help="Walltime (HH:MM:SS)"),
        account: str | None = typer.Option(None, "--account", "-A", help="Slurm account"),
        modules: list[str] = typer.Option([], "--module", help="Modules to load (repeatable)"),
        chdir: Path | None = typer.Option(None, "--chdir", "-D", help="Stage dir on disk (defaults to stage_dir arg)"),
        pre_cmd: list[str] = typer.Option([], "--pre-cmd", help="Commands before main command (repeatable)"),
        output: str = typer.Option("logs/slurm.out", "--output", "-o", help="Slurm stdout log"),
        error: str = typer.Option("logs/slurm.err", "--error", "-e", help="Slurm stderr log"),
        submit_job: bool = typer.Option(False, "--submit", help="Submit via sbatch"),
        remote_host: str | None = typer.Option(None, "--remote-host", "-H", help="SSH to remote host and submit there"),
        remote_dir: str | None = typer.Option(
            None, "--remote-dir", "-R",
            help="Full path to stage dir on remote host (required with --remote-host)",
        ),
    ) -> None:
        """Render an sbatch script and optionally submit it to Slurm.

        Local submission (--submit without --remote-host):
          Calls sbatch directly (needs sbatch on PATH).

        Remote submission (--submit --remote-host <host> --remote-dir <path>):
          1. Renders sbatch without Windows paths (uses ``$SLURM_SUBMIT_DIR``)
          2. Checks the remote logs/ dir for conflicts
          3. Creates remote logs/ directory
          4. Uploads the sbatch script via SCP
          5. SSHs in and runs ``sbatch``
          cp2kpal does NOT need to be installed on the remote host.
        """
        resolved_dir = stage_dir.resolve()
        work_dir = chdir.resolve() if chdir else resolved_dir
        name = job_name or resolved_dir.name

        settings = SlurmSettings(
            partition=partition,
            ntasks=ntasks,
            cpus_per_task=cpus_per_task,
            memory_gb=memory_gb,
            walltime=walltime,
            account=account,
            modules=modules,
        )

        # For remote: render WITHOUT chdir so script uses cd "$SLURM_SUBMIT_DIR"
        script = render_sbatch(
            settings,
            job_name=name,
            command=cmd,
            chdir=None if remote_host else work_dir,
            output=output,
            error=error,
            pre_commands=pre_cmd if pre_cmd else None,
        )

        script_path = resolved_dir / "logs" / "submit.sbatch"
        script_path.parent.mkdir(parents=True, exist_ok=True)
        write_sbatch(script_path, script)

        row: dict[str, str | bool] = {
            "stage": resolved_dir.name,
            "script": str(script_path),
            "submitted": False,
            "job_id": "",
        }

        if submit_job:
            if remote_host:
                if not remote_dir:
                    raise CliError(
                        "REMOTE_DIR_REQUIRED",
                        "--remote-dir is required when --remote-host is used with --submit",
                    )
                row["remote_host"] = remote_host

                # Conflict check: does the remote logs/submit.sbatch already exist?
                remote_sbatch = f"{remote_dir}/logs/submit.sbatch"
                _check_remote_conflict(remote_host, remote_sbatch, "submit script")

                # Create remote logs/ dir
                mkdir = _ssh_run(remote_host, f"mkdir -p {shlex.quote(remote_dir)}/logs")
                if mkdir.returncode != 0:
                    raise CliError(
                        "REMOTE_MKDIR_FAILED",
                        f"Failed to create remote directory: {mkdir.stderr.strip()}",
                    )

                # Upload sbatch script via SCP
                scp = subprocess.run(
                    ["scp", str(script_path), f"{remote_host}:{remote_sbatch}"],
                    capture_output=True, text=True, check=False,
                )
                if scp.returncode != 0:
                    raise CliError(
                        "SCP_FAILED",
                        f"Failed to upload sbatch script: {scp.stderr.strip()}",
                    )

                # Execute sbatch on remote
                result = subprocess.run(
                    ["ssh", remote_host, f"cd {shlex.quote(remote_dir)} && sbatch logs/submit.sbatch"],
                    capture_output=True, text=True, check=False,
                )
                row["submitted"] = result.returncode == 0
                row["job_id"] = result.stdout.strip()
                if result.returncode != 0:
                    raise CliError(
                        "SBATCH_REMOTE_FAILED",
                        f"sbatch failed on remote: {result.stderr.strip()}",
                    )
            else:
                sbatch_bin = shutil.which("sbatch")
                if sbatch_bin is None:
                    raise CliError(
                        "SLURM_UNAVAILABLE",
                        "sbatch is not available locally. Use --remote-host to submit remotely.",
                    )
                result = submit_sbatch(script_path)
                row["submitted"] = result.returncode == 0
                row["job_id"] = result.stdout.strip()

        print_data([row])

    # ── sync-run ──────────────────────────────────────────────────────────

    @main_app.command("sync-run")
    def sync_run(
        run_dir: Path = typer.Argument(..., help="Local run directory to sync to HPC"),
        remote_host: str = typer.Option(..., "--remote-host", "-H", help="SSH host alias (e.g. user@cluster)"),
        remote_root: str = typer.Option(
            "/HOME/paratera_xy/pxyl068/cp2kpal/runs",
            "--remote-root",
            "-R",
            help="Remote parent directory for runs",
        ),
        dry_run: bool = typer.Option(True, "--dry-run/--execute", help="Print sync command without executing"),
    ) -> None:
        """Copy a prepared run directory to a remote HPC cluster via tar+ssh."""
        resolved = run_dir.resolve()
        if not resolved.exists():
            raise CliError(
                "RUN_DIR_NOT_FOUND",
                f"Run directory not found: {resolved}",
                path=str(resolved),
                suggestion="Prepare the run locally before syncing it to HPC.",
            )

        remote_path = f"{remote_root}/{resolved.name}"

        if not dry_run:
            # Conflict check: does the remote run directory already exist?
            _check_remote_conflict(remote_host, remote_path, "run directory")

        sync_run_to_remote(
            local_run_dir=resolved,
            remote_host=remote_host,
            remote_root=remote_root,
            dry_run=dry_run,
        )

        if not dry_run:
            print_data([
                {
                    "run": resolved.name,
                    "remote": f"{remote_host}:{remote_path}",
                    "status": "synced",
                }
            ])

    # ── sync-back ────────────────────────────────────────────────────────

    @main_app.command("sync-back")
    def sync_back(
        run_dir: Path = typer.Argument(..., help="Local run directory to sync back to"),
        remote_host: str = typer.Option(..., "--remote-host", "-H", help="SSH host alias"),
        remote_root: str = typer.Option(
            "/HOME/paratera_xy/pxyl068/cp2kpal/runs",
            "--remote-root",
            "-R",
            help="Remote parent directory for runs",
        ),
        pattern: list[str] = typer.Option(
            ["*/outputs/", "*/logs/", "*/metadata/"],
            "--pattern",
            "-p",
            help="Glob patterns to sync back (repeatable, relative to run dir)",
        ),
        dry_run: bool = typer.Option(True, "--dry-run/--execute", help="Print sync command without executing"),
    ) -> None:
        """Sync outputs/logs/metadata back from remote HPC to the local run directory."""
        resolved = run_dir.resolve()
        if not resolved.exists():
            resolved.mkdir(parents=True, exist_ok=True)

        sync_run_from_remote(
            local_run_dir=resolved,
            remote_host=remote_host,
            remote_root=remote_root,
            patterns=pattern if pattern else None,
            dry_run=dry_run,
        )

        if not dry_run:
            print_data([
                {
                    "run": resolved.name,
                    "remote": f"{remote_host}:{remote_root}",
                    "status": "synced_back",
                }
            ])