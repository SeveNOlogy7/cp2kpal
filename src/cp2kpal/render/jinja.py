"""Generic CP2K template rendering utilities.

Provides Jinja2 environment setup, dispersion type mapping, and
input file validation that are independent of any specific workflow.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from jinja2 import Environment, PackageLoader, select_autoescape

REQUIRED_SECTIONS = ("&GLOBAL", "&FORCE_EVAL", "&DFT", "&SUBSYS")

CP2K_DISPERSION_TYPES: dict[str, str] = {
    "D3_BJ": "DFTD3(BJ)",
}


def template_environment(package: str = "cp2kpal", templates_dir: str = "templates") -> Environment:
    """Create a Jinja2 environment for CP2K input templates.

    Args:
        package: Python package containing the templates directory.
        templates_dir: Name of the templates subdirectory.
    """
    return Environment(
        loader=PackageLoader(package, templates_dir),
        autoescape=select_autoescape(default=False),
        trim_blocks=True,
        lstrip_blocks=True,
    )


def cp2k_dispersion_type(value: str) -> str:
    """Map a dispersion key to its CP2K input string."""
    return CP2K_DISPERSION_TYPES.get(value, value)


def validate_required_sections(
    text: str,
    *,
    require_motion: bool = False,
    required: tuple[str, ...] = REQUIRED_SECTIONS,
) -> None:
    """Raise RuntimeError if a rendered CP2K input is missing required sections."""
    for section in required:
        if section not in text:
            raise RuntimeError(f"Missing required section {section} in rendered CP2K input")
    if require_motion and "&MOTION" not in text:
        raise RuntimeError("Missing required section &MOTION in rendered CP2K input")


def run_cp2k(
    command: str,
    workdir: Path,
    *,
    timeout: int | None = None,
) -> tuple[int, str, str]:
    """Run a CP2K command in a working directory.

    Returns (returncode, stdout, stderr).
    """
    result = subprocess.run(
        command,
        shell=True,
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return result.returncode, result.stdout, result.stderr
