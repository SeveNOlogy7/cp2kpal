from __future__ import annotations

from pathlib import Path

import yaml

from .env import utc_now
from .hash import uv_lock_hash
from .models import StageMetadata


def write_stage_metadata(
    stage_dir: Path,
    *,
    stage_id: str,
    attempt: int,
    config_hash: str,
    code_version: str,
    status: str = "prepared",
    inputs: dict[str, str] | None = None,
    outputs: dict[str, str | list[str]] | None = None,
    slurm: dict[str, str | None] | None = None,
    tags: dict[str, str] | None = None,
    extra: dict[str, object] | None = None,
    uv_lock_hash_value: str | None = None,
) -> Path:
    metadata = StageMetadata(
        stage_id=stage_id,
        attempt=attempt,
        status=status,
        created_at=utc_now(),
        config_hash=config_hash,
        uv_lock_hash=uv_lock_hash_value or uv_lock_hash(),
        code_version=code_version,
        inputs=inputs or {},
        outputs=outputs or {},
        slurm=slurm or {},
        tags=tags or {},
        extra=extra or {},
    )
    path = stage_dir / "metadata" / "stage.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(metadata.model_dump(mode="json"), sort_keys=False), encoding="utf-8")
    return path
