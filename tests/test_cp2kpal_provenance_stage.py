from __future__ import annotations

from pathlib import Path

import yaml

from cp2kpal.provenance import write_stage_metadata
from cp2kpal.provenance.env import git_version
from cp2kpal.provenance.hash import config_hash


class _DummyConfig:
    """Stand-in for a pydantic config — just needs model_dump."""

    def model_dump(self, mode: str = "json") -> dict:
        return {"name": "dummy"}


dummy_cfg = _DummyConfig()


def test_write_stage_metadata_creates_yaml(tmp_path: Path) -> None:
    stage_dir = tmp_path / "neb_attempt1"
    path = write_stage_metadata(
        stage_dir,
        stage_id="neb",
        attempt=1,
        config_hash=config_hash(dummy_cfg),  # type: ignore[arg-type]
        code_version=git_version(),
        inputs={"cp2k_input": "inputs/cp2k.inp"},
        slurm={"job_id": None, "script": "logs/submit.sbatch"},
    )
    assert path.exists()
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert payload["stage_id"] == "neb"
    assert payload["attempt"] == 1
    assert payload["inputs"]["cp2k_input"] == "inputs/cp2k.inp"
    assert payload["status"] == "prepared"


def test_write_stage_metadata_with_tags_and_extra(tmp_path: Path) -> None:
    stage_dir = tmp_path / "scf_sweep_baseline_attempt1"
    path = write_stage_metadata(
        stage_dir,
        stage_id="scf_sweep_baseline",
        attempt=1,
        config_hash=config_hash(dummy_cfg),  # type: ignore[arg-type]
        code_version=git_version(),
        inputs={"cp2k_input": "inputs/cp2k.inp"},
        tags={"angle_id": "angle_21p7868", "site_id": "site_smoke_0001"},
        extra={"scf_profile": {"profile_id": "baseline_ot", "max_scf": 100}},
    )
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert payload["tags"]["angle_id"] == "angle_21p7868"
    assert payload["tags"]["site_id"] == "site_smoke_0001"
    assert payload["extra"]["scf_profile"]["profile_id"] == "baseline_ot"


def test_write_stage_metadata_metadata_dir_created(tmp_path: Path) -> None:
    stage_dir = tmp_path / "neb_attempt1"
    path = write_stage_metadata(
        stage_dir,
        stage_id="neb",
        attempt=1,
        config_hash="sha256:abc",
        code_version="v0.1.0",
    )
    assert path.parent.name == "metadata"
    assert (stage_dir / "metadata").is_dir()
