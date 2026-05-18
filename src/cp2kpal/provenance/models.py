from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Provenance(BaseModel):
    """Generic provenance metadata for any CP2K computational workflow."""

    model_config = ConfigDict(extra="forbid")

    config_hash: str
    uv_lock_hash: str | None = None
    code_version: str
    cp2k_version: str | None = None


class StageMetadata(BaseModel):
    """Metadata for a single workflow stage (preparation, SCF sweep, NEB, etc.).

    Domain-specific identifiers (angle_id, site_id, geometry_path, etc.) should
    be stored in ``tags``; structured payloads (SCF profiles, convergence stats)
    go in ``extra``.
    """

    model_config = ConfigDict(extra="forbid")

    stage_id: str
    attempt: int = 1
    status: str = "prepared"
    created_at: str
    config_hash: str
    uv_lock_hash: str | None = None
    code_version: str
    inputs: dict[str, str] = Field(default_factory=dict)
    outputs: dict[str, str | list[str]] = Field(default_factory=dict)
    slurm: dict[str, str | None] = Field(default_factory=dict)
    failure_reason: str | None = None
    tags: dict[str, str] = Field(default_factory=dict)
    extra: dict[str, object] = Field(default_factory=dict)
