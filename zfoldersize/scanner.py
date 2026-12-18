"""Recursive folder scanner (the 'du' engine)."""

from __future__ import annotations

import os
import stat
import sys
import time
from typing import Callable, Optional, Sequence, Set, Tuple

from .model import Node, ScanResult, ScanStats
from .utils import now_iso, win_long_path

ProgressCallback = Callable[[str, int, int, int], None]
CancelCallback = Callable[[], bool]

DEFAULT_SKIP_NAMES = frozenset(
    {
        "$recycle.bin",
        "system volume information",
        "$windows.~ws",
        "$windows.~bt",
    }
)


class ScanCancelled(Exception):
    """Raised when the user cancels an in-progress scan."""


def _safe_stat(path: str, follow_symlinks: bool) -> Optional[os.stat_result]:
    try:
        return os.stat(win_long_path(path), follow_symlinks=follow_symlinks)
    except (OSError, ValueError):
        return None


def _entry_stat(entry: os.DirEntry, follow_symlinks: bool) -> Optional[os.stat_result]:
    """Stat a scandir entry without rebuilding its full path.

    ``DirEntry.stat`` uses the directory handle on Windows, so it also works
    for paths longer than MAX_PATH (260 characters).
    """
    try:
        return entry.stat(follow_symlinks=follow_symlinks)
    except (OSError, ValueError):
        return None


def scan_tree(
    root: str,
    *,
    follow_symlinks: bool = False,
    skip_names: Optional[Sequence[str]] = None,
    progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCallback] = None,
) -> ScanResult:
    """Scan *root* and return a :class:`ScanResult`.

    ``progress`` is called as ``progress(current_path, dirs, files, bytes)``.
    ``should_cancel`` is checked regularly; raise :class:`ScanCancelled` via a
    callback check (the scanner raises it itself when it returns True).
    """
    root_path = os.path.abspath(os.path.expanduser(str(root)))
    if not os.path.isdir(root_path):
        raise NotADirectoryError(f"Not a folder: {root_path}")

    old_limit = sys.getrecursionlimit()
    if old_limit < 10000:
        sys.setrecursionlimit(10000)

    skips = frozenset(name.lower() for name in (skip_names or DEFAULT_SKIP_NAMES))
    visited_inodes: Set[Tuple[int, int]] = set()
    counters = {"dirs": 0, "files": 0, "bytes": 0, "skipped": 0}
    errors: list[str] = []
    started = time.perf_counter()
    last_progress = 0.0

    def tick(path: str, force: bool = False) -> None:
        nonlocal last_progress
        now = time.perf_counter()
        if not force and now - last_progress < 0.08:
            return
        last_progress = now
        if progress:
            progress(path, counters["dirs"], counters["files"], counters["bytes"])

    def check_cancel() -> None:
        if should_cancel and should_cancel():
            raise ScanCancelled()

    def build(path: str, parent: Optional[Node], depth: int) -> Node:
        check_cancel()
        name = os.path.basename(path.rstrip(os.sep)) or path
        # Use os.stat (not DirEntry.stat) for folders: on Windows the cached
        # entry stat reports st_ino == 0, which would break loop detection.
        st = _safe_stat(path, follow_symlinks)
        if st is None:
            err = "Cannot read this item"
            errors.append(f"{path}: {err}")
            return Node(path=path, name=name, is_dir=False, error=err, parent=parent)

        is_dir = stat.S_ISDIR(st.st_mode)
        node = Node(path=path, name=name, is_dir=is_dir, parent=parent)

        if not is_dir:
            node.size = node.own_size = max(st.st_size, 0)
            node.file_count = 1
            counters["files"] += 1
            counters["bytes"] += node.size
            tick(path)
            return node

        # Folder: guard against junctions/symlink loops.
        inode = (st.st_dev, st.st_ino)
        if inode in visited_inodes:
            node.error = "Skipped (duplicate volume/inode, likely a link loop)"
            return node
        visited_inodes.add(inode)

        counters["dirs"] += 1
        tick(path)

        try:
            with os.scandir(win_long_path(path)) as iterator:
                entries = list(iterator)
        except OSError as exc:
            node.error = str(exc)
            errors.append(f"{path}: {exc}")
            return node

        for entry in entries:
            check_cancel()
            if entry.name.lower() in skips:
                counters["skipped"] += 1
                continue
            # Build the path from the original (non-prefixed) parent path so
            # the \\?\ long-path prefix never leaks into stored nodes.
            child_path = os.path.join(path, entry.name)
            try:
                entry_is_link = entry.is_symlink()
            except OSError:
                entry_is_link = False

            if entry_is_link and not follow_symlinks:
                size = 0
                child_st = _entry_stat(entry, False)
                if child_st is not None:
                    size = max(child_st.st_size, 0)
                child = Node(
                    path=child_path,
                    name=entry.name,
                    is_dir=False,
                    size=size,
                    own_size=size,
                    file_count=1,
                    parent=node,
                    error="Shortcut/link (not followed)",
                )
                counters["files"] += 1
                counters["bytes"] += size
                node.children.append(child)
                continue

            try:
                entry_is_dir = entry.is_dir(follow_symlinks=follow_symlinks)
            except OSError:
                entry_is_dir = False

            if entry_is_dir:
                child = build(child_path, node, depth + 1)
            else:
                child_st = _entry_stat(entry, follow_symlinks)
                size = max(child_st.st_size, 0) if child_st else 0
                child = Node(
                    path=child_path,
                    name=entry.name,
                    is_dir=False,
                    size=size,
                    own_size=size,
                    file_count=1,
                    parent=node,
                    error=None if child_st else "Cannot read size",
                )
                if not child_st:
                    errors.append(f"{child_path}: cannot read size")
                counters["files"] += 1
                counters["bytes"] += size
                tick(child_path)
            node.children.append(child)

        for child in node.children:
            node.size += child.size
            node.file_count += child.file_count
            node.dir_count += child.dir_count + (1 if child.is_dir else 0)
        node.own_size = sum(c.size for c in node.children if not c.is_dir)
        return node

    try:
        root_node = build(root_path, None, 0)
    finally:
        sys.setrecursionlimit(old_limit)

    root_node.name = root_path
    elapsed = time.perf_counter() - started
    stats = ScanStats(
        root=root_path,
        scanned_at=now_iso(),
        elapsed_seconds=elapsed,
        total_size=root_node.size,
        file_count=root_node.file_count,
        dir_count=root_node.dir_count,
        errors=errors,
        skipped=counters["skipped"],
        follow_symlinks=follow_symlinks,
    )
    tick(root_path, force=True)
    return ScanResult(root_node=root_node, stats=stats)
