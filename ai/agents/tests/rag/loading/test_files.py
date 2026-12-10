from pathlib import Path

import pytest

from agents.rag.config import FileLimits, load_rag_config
from agents.rag.errors import RepoTooLargeError
from agents.rag.loading.files import list_source_files

LIMITS = FileLimits(
    max_file_bytes=1000, max_files=10, skip_dirs=frozenset({"node_modules"})
)


def _write(root: Path, rel: str, content: str | bytes = "x") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content)


def test_skips_skip_dirs(tmp_path):
    _write(tmp_path, "app.py")
    _write(tmp_path, "node_modules/lib.js")
    assert list_source_files(tmp_path, LIMITS) == [Path("app.py")]


def test_skips_gitignored_files_and_folders(tmp_path):
    _write(tmp_path, ".gitignore", "*.log\nbuild/\n")
    _write(tmp_path, "app.py")
    _write(tmp_path, "a.log")
    _write(tmp_path, "build/out.js")
    assert list_source_files(tmp_path, LIMITS) == [Path(".gitignore"), Path("app.py")]


def test_skips_binary_empty_and_oversized_files(tmp_path):
    _write(tmp_path, "app.py")
    _write(tmp_path, "image.png", b"abc\0def")
    _write(tmp_path, "empty.py", "")
    _write(tmp_path, "huge.js", "x" * 2000)
    assert list_source_files(tmp_path, LIMITS) == [Path("app.py")]


def test_skips_symlink_outside_repo(tmp_path):
    repo = tmp_path / "repo"
    _write(repo, "app.py")
    _write(tmp_path, "secret.txt", "key")
    try:
        (repo / "link.py").symlink_to(tmp_path / "secret.txt")
    except OSError:
        pytest.skip("symlinks not allowed on this machine")
    assert list_source_files(repo, LIMITS) == [Path("app.py")]


def test_raises_when_too_many_files(tmp_path):
    for i in range(LIMITS.max_files + 1):
        _write(tmp_path, f"f{i}.py")
    with pytest.raises(RepoTooLargeError):
        list_source_files(tmp_path, LIMITS)


def test_returns_sorted_relative_paths(tmp_path):
    for rel in ("b.py", "src/c.py", "a.py"):
        _write(tmp_path, rel)
    assert list_source_files(tmp_path, LIMITS) == [
        Path("a.py"),
        Path("b.py"),
        Path("src/c.py"),
    ]


def test_load_rag_config_rejects_unknown_keys(tmp_path, monkeypatch):
    bad = tmp_path / "rag.yaml"
    bad.write_text(
        "files:\n  max_file: 1\n  max_files: 1\n  max_file_bytes: 1\n  skip_dirs: []\n"
    )
    monkeypatch.setenv("AGENTS_RAG_FILE", str(bad))
    with pytest.raises(ValueError):
        load_rag_config()
