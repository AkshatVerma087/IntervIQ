"""File filter: picks the files of a cloned repo worth indexing.

The repo is untrusted: symlinks are never followed and every file must stay
inside the repo folder (rules.md §3).
"""

import os
import stat
from collections.abc import Iterator
from pathlib import Path

from pathspec import GitIgnoreSpec

from .config import FileLimits

_SNIFF_BYTES = 8192  # git checks the first 8 KB for a zero byte


class RepoTooLargeError(Exception):
    """The repo has more files to index than max_files."""


def list_source_files(root: Path, limits: FileLimits) -> list[Path]:
    """The files under `root` worth indexing, as sorted paths relative to `root`."""
    root = root.resolve()
    ignored = _gitignore(root)
    found = []
    for path in _walk(root, limits.skip_dirs, ignored):
        if _is_indexable(path, root, limits.max_file_bytes):
            found.append(path.relative_to(root))
            if len(found) > limits.max_files:
                raise RepoTooLargeError(f"more than {limits.max_files} files to index")
    return sorted(found)


def _gitignore(root: Path) -> GitIgnoreSpec:
    file = root / ".gitignore"
    if file.is_symlink() or not file.is_file():
        return GitIgnoreSpec.from_lines([])
    lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
    return GitIgnoreSpec.from_lines(lines)


def _walk(
    root: Path, skip_dirs: frozenset[str], ignored: GitIgnoreSpec
) -> Iterator[Path]:
    for folder, subfolders, files in os.walk(root):
        here = Path(folder)
        rel = here.relative_to(root)
        # Folders get a trailing "/" so gitignore folder patterns like build/ match.
        subfolders[:] = [
            d
            for d in subfolders
            if d not in skip_dirs and not ignored.match_file(f"{(rel / d).as_posix()}/")
        ]
        for name in files:
            if not ignored.match_file((rel / name).as_posix()):
                yield here / name


def _is_indexable(path: Path, root: Path, max_bytes: int) -> bool:
    # lstat describes a symlink itself, so S_ISREG rejects links, devices and pipes.
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        return False
    if info.st_size == 0 or info.st_size > max_bytes:
        return False
    if not path.resolve().is_relative_to(root):
        return False
    with path.open("rb") as f:
        return b"\0" not in f.read(_SNIFF_BYTES)
