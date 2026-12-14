"""Data model for scan results, disk usage, move groups and plans."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from typing import Iterator, List, Optional

from .utils import drive_of, human_size, now_iso, percent


@dataclass
class Node:
    """One file or folder in the scanned tree.

    ``size`` is the recursive size for folders and the file size for files.
    ``own_size`` is the size of files directly inside a folder.
    """

    path: str
    name: str
    is_dir: bool
    size: int = 0
    own_size: int = 0
    file_count: int = 0
    dir_count: int = 0  # descendant folders, excluding self
    children: List["Node"] = field(default_factory=list)
    parent: Optional["Node"] = field(default=None, repr=False, compare=False)
    error: Optional[str] = None

    @property
    def kind(self) -> str:
        return "Folder" if self.is_dir else "File"

    def iter_all(self) -> Iterator["Node"]:
        """Iterate self + all descendants iteratively (no recursion limit)."""
        stack = [self]
        while stack:
            node = stack.pop()
            yield node
            stack.extend(reversed(node.children))

    def iter_dirs(self) -> Iterator["Node"]:
        for node in self.iter_all():
            if node.is_dir:
                yield node

    def summary(self, total: int = 0) -> str:
        base = f"{self.name} — {human_size(self.size)}"
        if self.is_dir:
            base += f" · {self.file_count:,} files · {self.dir_count:,} subfolders"
        if total:
            base += f" · {percent(self.size, total):.2f}% of root"
        return base


@dataclass
class DiskUsage:
    total: int
    used: int
    free: int
    path: str = ""

    @classmethod
    def for_path(cls, path: str) -> "DiskUsage":
        path = os.path.abspath(os.path.expanduser(str(path)))
        # disk_usage works with a file or a directory; fall back to its parent.
        probe = path if os.path.exists(path) else os.path.dirname(path) or os.sep
        try:
            usage = shutil.disk_usage(probe)
        except OSError:
            probe = drive_of(path)
            usage = shutil.disk_usage(probe)
        return cls(total=usage.total, used=usage.used, free=usage.free, path=probe)

    @property
    def used_pct(self) -> float:
        return percent(self.used, self.total)

    @property
    def free_pct(self) -> float:
        return percent(self.free, self.total)


@dataclass
class ScanStats:
    root: str
    scanned_at: str = field(default_factory=now_iso)
    elapsed_seconds: float = 0.0
    total_size: int = 0
    file_count: int = 0
    dir_count: int = 0
    errors: List[str] = field(default_factory=list)
    skipped: int = 0
    follow_symlinks: bool = False


@dataclass
class ScanResult:
    root_node: Node
    stats: ScanStats

    @property
    def root(self) -> str:
        return self.stats.root

    @property
    def total_size(self) -> int:
        return self.stats.total_size

    def index(self) -> dict[str, Node]:
        """Map normalized absolute path -> node."""
        return {os.path.normcase(os.path.abspath(n.path)): n for n in self.root_node.iter_all()}


@dataclass
class MoveGroup:
    """A named destination used by 'move' plan items."""

    name: str
    target: str
    note: str = ""

    def to_dict(self) -> dict:
        return {"name": self.name, "target": self.target, "note": self.note}

    @classmethod
    def from_dict(cls, data: dict) -> "MoveGroup":
        return cls(
            name=str(data.get("name", "")).strip(),
            target=str(data.get("target", "")).strip(),
            note=str(data.get("note", "")),
        )


@dataclass
class PlanItem:
    """A single simulated action: delete a path or move it into a group."""

    path: str
    action: str  # "delete" | "move"
    size: int = 0
    group: Optional[str] = None
    target: Optional[str] = None
    kind: str = "folder"
    force_merge: bool = False  # move into an existing destination, copying only changed files

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "action": self.action,
            "size": self.size,
            "group": self.group,
            "target": self.target,
            "kind": self.kind,
            "force_merge": self.force_merge,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PlanItem":
        return cls(
            path=str(data.get("path", "")),
            action=str(data.get("action", "delete")).lower(),
            size=int(data.get("size", 0) or 0),
            group=data.get("group"),
            target=data.get("target"),
            kind=str(data.get("kind", "folder")),
            force_merge=bool(data.get("force_merge", False)),
        )

    @property
    def display_size(self) -> str:
        return human_size(self.size)

    @property
    def destination(self) -> str:
        return self.target or "(no target)"


@dataclass
class Simulation:
    """Result of a what-if calculation."""

    freed_on_drive: dict[str, int] = field(default_factory=dict)
    added_on_drive: dict[str, int] = field(default_factory=dict)
    delete_count: int = 0
    move_count: int = 0
    delete_bytes: int = 0
    move_bytes: int = 0
    warnings: List[str] = field(default_factory=list)

    def net_for_drive(self, drive: str) -> int:
        return self.freed_on_drive.get(drive, 0) - self.added_on_drive.get(drive, 0)

    @property
    def total_deletes(self) -> int:
        return self.delete_bytes
