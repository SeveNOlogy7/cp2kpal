from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from cp2kpal.provenance import artifact_hashes, config_hash, hash_file, hash_text, uv_lock_hash


def test_hash_text_is_deterministic() -> None:
    assert hash_text("hello") == hash_text("hello")
    assert hash_text("hello").startswith("sha256:")
    assert hash_text("a") != hash_text("b")


def test_hash_file(tmp_path: Path) -> None:
    path = tmp_path / "test.txt"
    path.write_text("content", encoding="utf-8")
    result = hash_file(path)
    assert result is not None
    assert result.startswith("sha256:")

    missing = tmp_path / "missing.txt"
    assert hash_file(missing) is None


def test_artifact_hashes(tmp_path: Path) -> None:
    existing = tmp_path / "a.txt"
    existing.write_text("data", encoding="utf-8")
    result = artifact_hashes({"present": existing, "absent": None, "missing": tmp_path / "gone.txt"})
    assert result["present"] is not None
    assert result["present"].startswith("sha256:")
    assert result["absent"] is None
    assert result["missing"] is None


def test_config_hash_with_model() -> None:
    class Demo(BaseModel):
        name: str = "test"
        value: int = 42

    h1 = config_hash(Demo())
    assert h1.startswith("sha256:")
    assert config_hash(Demo()) == h1


def test_uv_lock_hash(tmp_path: Path) -> None:
    lock = tmp_path / "uv.lock"
    assert uv_lock_hash(lock) is None
    lock.write_text("content", encoding="utf-8")
    assert uv_lock_hash(lock) is not None
