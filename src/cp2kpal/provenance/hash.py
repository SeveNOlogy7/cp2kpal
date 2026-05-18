from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel


def hash_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def hash_file(path: Path) -> str | None:
    if not path.exists():
        return None
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def artifact_hashes(paths: dict[str, Path | None]) -> dict[str, str | None]:
    return {name: hash_file(path) if path is not None else None for name, path in paths.items()}


def config_hash(config: BaseModel) -> str:
    payload = json.dumps(config.model_dump(mode="json"), sort_keys=True)
    return hash_text(payload)


def uv_lock_hash(path: Path = Path("uv.lock")) -> str | None:
    return hash_file(path)
