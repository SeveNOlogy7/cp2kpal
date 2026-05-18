from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResearchProject(StrictModel):
    """Serializable metadata for a research project."""

    name: str
    description: str = ""
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class Experiment(StrictModel):
    """Serializable metadata for an experiment within a project."""

    name: str
    description: str = ""
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    tags: dict[str, str] = Field(default_factory=dict)


class RunInfo(StrictModel):
    """Information about a run directory.

    ``path`` and ``experiment_path`` are stored as strings so YAML
    serialization stays clean — convert to ``Path`` at runtime when needed.
    """

    run_id: str
    description: str = ""
    created_at: str = ""
    source: str = ""  # "pipeline" | "hpc_import" | ""
    path: str = ""
    experiment_path: str = ""

    def path_obj(self) -> Path | None:
        return Path(self.path) if self.path else None

    def experiment_path_obj(self) -> Path | None:
        return Path(self.experiment_path) if self.experiment_path else None
