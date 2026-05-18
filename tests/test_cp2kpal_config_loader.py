from __future__ import annotations

from pathlib import Path

import pytest

from cp2kpal.config import (
    ConfigError,
    ProjectSettings,
    assert_work_dir_writable,
    load_config,
    write_default_config,
)


def test_write_and_load_default_config(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    write_default_config(path, ProjectSettings)

    config = load_config(path, ProjectSettings)

    assert config.name == "cp2k-project"
    assert config.work_dir == Path("work")


def test_write_default_refuses_overwrite_without_force(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    write_default_config(path, ProjectSettings)

    with pytest.raises(ConfigError) as exc_info:
        write_default_config(path, ProjectSettings)

    assert exc_info.value.code == "CONFIG_EXISTS"


def test_assert_work_dir_writable_creates_and_cleans_probe(tmp_path: Path) -> None:
    work_dir = tmp_path / "work"
    assert_work_dir_writable(work_dir)

    assert work_dir.exists()
    assert not (work_dir / ".cp2kpal_write_test").exists()
