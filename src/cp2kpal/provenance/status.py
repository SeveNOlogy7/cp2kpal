"""Update stage metadata — set status, failure_reason, and extra fields."""

from __future__ import annotations

from pathlib import Path

import yaml


def update_stage_status(
    stage_dir: Path,
    *,
    status: str,
    failure_reason: str | None = None,
    extra: dict[str, object] | None = None,
) -> Path:
    """Read existing stage.yaml, update status/failure_reason/extra, write back.

    Preserves all existing fields (inputs, outputs, slurm, tags, etc.).
    """
    meta_path = stage_dir / "metadata" / "stage.yaml"
    if not meta_path.exists():
        raise FileNotFoundError(f"Stage metadata not found: {meta_path}")

    with meta_path.open(encoding="utf-8") as f:
        meta = yaml.safe_load(f)

    meta["status"] = status
    if failure_reason is not None:
        meta["failure_reason"] = failure_reason
    if extra is not None:
        existing = meta.get("extra", {}) or {}
        existing.update(extra)
        meta["extra"] = existing

    meta_path.write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")
    return meta_path