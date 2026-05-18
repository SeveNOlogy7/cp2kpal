from __future__ import annotations

from pathlib import Path

from cp2kpal.storage import (
    create_stage_dirs,
    has_protected_artifacts,
    short_hash,
    stable_slug,
    stage_dir,
)


def test_create_stage_dirs(tmp_path: Path) -> None:
    stage = stage_dir(tmp_path, "run_a", "opt")
    dirs = create_stage_dirs(stage, extra_dirs=("metadata",))

    assert dirs["inputs"].is_dir()
    assert dirs["outputs"].is_dir()
    assert dirs["logs"].is_dir()
    assert dirs["metadata"].is_dir()


def test_slug_and_hash_are_stable() -> None:
    assert stable_slug("  SCF Sweep / OT  ") == "scf_sweep_ot"
    assert short_hash("abc", 8) == short_hash("abc", 8)


def test_has_protected_artifacts(tmp_path: Path) -> None:
    assert not has_protected_artifacts(tmp_path)
    output = tmp_path / "outputs"
    output.mkdir()
    (output / "cp2k.out").write_text("ok", encoding="utf-8")
    assert has_protected_artifacts(tmp_path)
