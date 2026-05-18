from __future__ import annotations

from cp2kpal.provenance import git_version, utc_now


def test_git_version_format() -> None:
    version = git_version()
    # Should at minimum return something (likely "unknown" outside git)
    assert isinstance(version, str)
    assert len(version) > 0


def test_utc_now_format() -> None:
    now = utc_now()
    assert now.endswith("Z")
    # ISO 8601 has T separator
    assert "T" in now
