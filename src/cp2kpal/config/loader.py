from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

import yaml
from pydantic import BaseModel, ValidationError

ModelT = TypeVar("ModelT", bound=BaseModel)


class ConfigError(ValueError):
    def __init__(self, code: str, message: str, path: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.path = path


def default_config_data(model_type: type[ModelT]) -> dict[str, Any]:
    return model_type().model_dump(mode="json")


def write_default_config(path: Path, model_type: type[ModelT], *, force: bool = False) -> None:
    if path.exists() and not force:
        raise ConfigError("CONFIG_EXISTS", f"Configuration already exists: {path}", str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(default_config_data(model_type), sort_keys=False), encoding="utf-8")


def load_raw_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError("CONFIG_MISSING", f"Configuration file not found: {path}", str(path))
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError("CONFIG_INVALID", "Configuration root must be a mapping", str(path))
    return data


def validate_config_data(
    data: dict[str, Any],
    model_type: type[ModelT],
    *,
    pre_validate: Callable[[dict[str, Any]], None] | None = None,
) -> ModelT:
    if pre_validate is not None:
        pre_validate(data)
    try:
        return model_type.model_validate(data)
    except ValidationError as exc:
        first = exc.errors()[0]
        path = ".".join(str(part) for part in first.get("loc", ())) or None
        message = first.get("msg", "Invalid configuration")
        raise ConfigError("CONFIG_INVALID", message, path) from exc


def load_config(
    path: Path,
    model_type: type[ModelT],
    *,
    pre_validate: Callable[[dict[str, Any]], None] | None = None,
    post_process: Callable[[ModelT], ModelT] | None = None,
) -> ModelT:
    config = validate_config_data(load_raw_config(path), model_type, pre_validate=pre_validate)
    if post_process is not None:
        return post_process(config)
    return config


def assert_work_dir_writable(work_dir: Path, *, probe_name: str = ".cp2kpal_write_test") -> None:
    try:
        work_dir.mkdir(parents=True, exist_ok=True)
        probe = work_dir / probe_name
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        raise ConfigError(
            "WORKDIR_NOT_WRITABLE",
            f"Work directory is not writable: {work_dir}",
            str(work_dir),
        ) from exc
