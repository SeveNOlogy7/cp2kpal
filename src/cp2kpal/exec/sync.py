"""Remote sync utilities for copying run directories to HPC via tar+ssh."""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path


def sync_run_to_remote(
    *,
    local_run_dir: Path,
    remote_host: str,
    remote_root: str,
    dry_run: bool = False,
) -> subprocess.CompletedProcess[bytes] | None:
    """Copy a local run directory to a remote HPC cluster via tar+ssh.

    Streams a tarball over SSH to avoid intermediate disk I/O. The remote
    directory hierarchy is:

        ``<remote_root>/<run_dir_name>/``

    Parameters
    ----------
    local_run_dir:
        Absolute path to the local run directory to transfer.
    remote_host:
        SSH host alias or ``user@host`` string.
    remote_root:
        Remote parent directory under which the run directory will be created.
    dry_run:
        If True, print the shell command without executing.

    Returns
    -------
    ``subprocess.CompletedProcess`` if the sync was executed, or ``None``
    during a dry run.

    Raises
    ------
    FileNotFoundError
        If ``tar`` or ``ssh`` is not found on PATH.
    """
    run_id = local_run_dir.name
    local_parent = str(local_run_dir.parent.resolve())

    if dry_run:
        cmd = (
            f"tar -C {shlex.quote(local_parent)} -cf - {shlex.quote(run_id)} | "
            f"ssh {shlex.quote(remote_host)} "
            f"\"mkdir -p {shlex.quote(remote_root)} && "
            f"cd {shlex.quote(remote_root)} && tar -xf -\""
        )
        print(f"[DRY-RUN] {cmd}")
        return None

    tar_proc = subprocess.Popen(
        ["tar", "-C", local_parent, "-cf", "-", run_id],
        stdout=subprocess.PIPE,
    )
    try:
        ssh_result = subprocess.run(
            [
                "ssh", remote_host,
                f"mkdir -p {shlex.quote(remote_root)} && "
                f"cd {shlex.quote(remote_root)} && tar -xf -",
            ],
            stdin=tar_proc.stdout,
            text=False,
        )
    finally:
        if tar_proc.stdout is not None:
            tar_proc.stdout.close()

    tar_returncode = tar_proc.wait()
    if tar_returncode != 0:
        raise RuntimeError(f"local tar command failed with exit code {tar_returncode}")
    if ssh_result.returncode != 0:
        raise RuntimeError(
            f"remote sync command failed with exit code {ssh_result.returncode}"
        )
    return ssh_result