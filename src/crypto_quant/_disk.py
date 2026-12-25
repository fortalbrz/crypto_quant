"""The free space where a path is or will be (private)."""

from __future__ import annotations

import shutil
from pathlib import Path


def nearest_folder(path: Path) -> Path:
    """The path, or the nearest one above it that exists; the root of the path when nothing of it exists."""
    while not path.exists() and path != path.parent:
        path = path.parent
    return path


def free_bytes(path: Path) -> int:
    """The bytes that are free where a path is or will be; no folder is made. An ``OSError`` when nobody can tell."""
    return shutil.disk_usage(nearest_folder(path)).free
