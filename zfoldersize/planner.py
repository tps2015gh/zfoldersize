"""Delete/move planning, validation, export and (opt-in) execution."""

from __future__ import annotations

import csv
import json
import os
import shutil
import stat
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Dict, Iterable, List, Optional

from .model import DiskUsage, MoveGroup, PlanItem, Simulation
from .utils import drive_of, human_size, now_iso, win_long_path

LogCallback = Callable[[str], None]

FORMAT_VERSION = 1


class PlanError(ValueError):
    """Raised for invalid plan operations."""


@dataclass
class Plan:
    """An ordered collection of delete/move operations plus their groups."""

    scan_root: str = ""
    groups: Dict[str, MoveGroup] = field(default_factory=dict)
    items: Dict[str, PlanItem] = field(default_factory=dict)  # normcase path -> item
    created_at: str = field(default_factory=now_iso)

    @staticmethod
    def key(path: str) -> str:
        return os.path.normcase(os.path.abspath(os.path.expanduser(str(path))))

    # -- mutations ---------------------------------------------------------
    def add_delete(self, path: str, size: int = 0, kind: str = "folder") -> PlanItem:
        item = PlanItem(path=path, action="delete", size=int(size or 0), kind=kind)
        self.items[self.key(path)] = item
        return item

    def add_move(
        self,
        path: str,
        group_name: str,
        size: int = 0,
        kind: str = "folder",
        explicit_target: Optional[str] = None,
        force_merge: bool = False,
    ) -> PlanItem:
        name = (group_name or "").strip()
        group = self.groups.get(name)
        if group is None and not (explicit_target or "").strip():
            raise PlanError(
                "A move needs a destination: select an existing group or create one "
                "with a target folder first."
            )
        if group is not None and not group.target.strip():
            raise PlanError(f"Group '{name}' has no target folder set.")
        target = (explicit_target or (group.target if group else "")).strip()
        if not target:
            raise PlanError("The move target folder is empty.")
        item = PlanItem(
            path=path,
            action="move",
            size=int(size or 0),
            group=name or None,
            target=target,
            kind=kind,
            force_merge=force_merge,
        )
        self.items[self.key(path)] = item
        return item

    def remove(self, path: str) -> bool:
        return self.items.pop(self.key(path), None) is not None

    def clear(self) -> None:
        self.items.clear()

    def get(self, path: str) -> Optional[PlanItem]:
        return self.items.get(self.key(path))

    def add_group(self, name: str, target: str, note: str = "") -> MoveGroup:
        name = (name or "").strip()
        target = (target or "").strip()
        if not name or not target:
            raise PlanError("A group needs both a name and a target folder.")
        group = MoveGroup(name=name, target=os.path.abspath(os.path.expanduser(target)), note=note)
        self.groups[name] = group
        # Keep already-planned moves pointing at this group in sync.
        for item in self.items.values():
            if item.group == name:
                item.target = group.target
        return group

    def remove_group(self, name: str) -> bool:
        removed = self.groups.pop(name, None) is not None
        for item in list(self.items.values()):
            if item.group == name:
                self.items.pop(self.key(item.path), None)
        return removed

    # -- queries -----------------------------------------------------------
    @property
    def delete_items(self) -> List[PlanItem]:
        return [i for i in self.items.values() if i.action == "delete"]

    @property
    def move_items(self) -> List[PlanItem]:
        return [i for i in self.items.values() if i.action == "move"]

    @property
    def total_size(self) -> int:
        return sum(i.size for i in self.items.values())

    def simulate(self, root_drive: Optional[str] = None) -> Simulation:
        """Compute what the plan would do to free space, per drive."""
        sim = Simulation()
        for item in self.items.values():
            source_drive = drive_of(item.path)
            if item.action == "delete":
                sim.delete_count += 1
                sim.delete_bytes += item.size
                sim.freed_on_drive[source_drive] = sim.freed_on_drive.get(source_drive, 0) + item.size
            elif item.action == "move":
                sim.move_count += 1
                sim.move_bytes += item.size
                target_drive = drive_of(item.target or "")
                if target_drive == source_drive:
                    # Moving within the same drive does not free space overall.
                    sim.warnings.append(
                        f"Move '{item.path}' stays on drive {source_drive}: "
                        "no net free space gained on that drive."
                    )
                else:
                    sim.freed_on_drive[source_drive] = (
                        sim.freed_on_drive.get(source_drive, 0) + item.size
                    )
                    sim.added_on_drive[target_drive] = (
                        sim.added_on_drive.get(target_drive, 0) + item.size
                    )
        return sim

    def projected_free(self, disk: DiskUsage, root_drive: Optional[str] = None) -> int:
        drive = root_drive or drive_of(disk.path)
        sim = self.simulate(drive)
        return max(0, disk.free + sim.net_for_drive(drive))

    def validate(self) -> List[str]:
        """Return a list of human readable problems (empty means OK)."""
        problems: List[str] = []
        for item in self.items.values():
            if not os.path.exists(win_long_path(item.path)):
                problems.append(f"Missing path: {item.path}")
            if item.action == "move":
                if not (item.target or "").strip():
                    problems.append(f"Move without target: {item.path}")
                elif not os.path.isdir(item.target):
                    problems.append(f"Target folder does not exist: {item.target}")
        # Overlapping paths: deleting a parent and a child double-counts space.
        keys = list(self.items)
        for i, first in enumerate(keys):
            for second in keys[i + 1 :]:
                if first == second:
                    continue
                if second.startswith(first.rstrip(os.sep) + os.sep) or first.startswith(
                    second.rstrip(os.sep) + os.sep
                ):
                    problems.append(f"Overlapping paths in plan: {first} / {second}")
        return problems

    # -- serialization -----------------------------------------------------
    def to_dict(self, disk: Optional[DiskUsage] = None, stats: Optional[dict] = None) -> dict:
        return {
            "format": "zfoldersize-plan",
            "version": FORMAT_VERSION,
            "created_at": self.created_at,
            "scan_root": self.scan_root,
            "groups": [g.to_dict() for g in self.groups.values()],
            "items": [i.to_dict() for i in self.items.values()],
            "summary": {
                "planned_bytes": self.total_size,
                "delete_count": len(self.delete_items),
                "move_count": len(self.move_items),
            },
            "disk": (
                {"path": disk.path, "total": disk.total, "used": disk.used, "free": disk.free}
                if disk
                else None
            ),
            "scan_stats": stats or None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Plan":
        plan = cls(
            scan_root=str(data.get("scan_root", "")),
            created_at=str(data.get("created_at", now_iso())),
        )
        for raw in data.get("groups", []):
            group = MoveGroup.from_dict(raw)
            if group.name:
                plan.groups[group.name] = group
        for raw in data.get("items", []):
            item = PlanItem.from_dict(raw)
            if item.path:
                plan.items[cls.key(item.path)] = item
        return plan

    def save_json(self, path: str, disk: Optional[DiskUsage] = None, stats: Optional[dict] = None) -> str:
        path = os.path.abspath(os.path.expanduser(str(path)))
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(disk, stats), handle, indent=2, ensure_ascii=False)
        return path

    @classmethod
    def load_json(cls, path: str) -> "Plan":
        with open(os.path.abspath(os.path.expanduser(str(path))), "r", encoding="utf-8") as handle:
            return cls.from_dict(json.load(handle))

    @classmethod
    def load_csv(cls, path: str) -> "Plan":
        """Import the CSV list produced by :meth:`save_csv`.

        Move rows are rebuilt into groups using their ``group``/``target``
        columns, so an imported CSV behaves like a JSON manifest.
        """
        plan = cls()
        with open(os.path.abspath(os.path.expanduser(str(path))), "r",
                  encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                raw_path = (row.get("path") or "").strip()
                action = (row.get("action") or "").strip().lower()
                if not raw_path or action not in ("delete", "move"):
                    continue
                try:
                    size = int(float(row.get("size_bytes") or 0))
                except (TypeError, ValueError):
                    size = 0
                group = (row.get("group") or "").strip()
                target = (row.get("target") or "").strip()
                raw_flag = (row.get("force_merge") or "").strip().lower()
                force_merge = raw_flag in ("1", "true", "yes", "y", "merge")

                item = PlanItem(
                    path=raw_path,
                    action=action,
                    size=size,
                    group=group or None,
                    target=os.path.abspath(os.path.expanduser(target)) if target else None,
                    kind="folder",
                    force_merge=force_merge,
                )
                if action == "move" and item.target:
                    if not group:
                        group = "Imported target"
                        item.group = group
                    if group not in plan.groups:
                        plan.groups[group] = MoveGroup(name=group, target=item.target)
                plan.items[cls.key(raw_path)] = item
        return plan

    def save_csv(self, path: str) -> str:
        path = os.path.abspath(os.path.expanduser(str(path)))
        with open(path, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                ["action", "path", "size_bytes", "size_human", "group", "target", "force_merge"]
            )
            for item in self.items.values():
                writer.writerow(
                    [
                        item.action,
                        item.path,
                        item.size,
                        human_size(item.size),
                        item.group or "",
                        item.target or "",
                        "1" if item.force_merge else "0",
                    ]
                )
        return path

    def save_powershell(self, path: str) -> str:
        """Write a safe .ps1: it only prints actions unless ``-Execute`` is given."""
        path = os.path.abspath(os.path.expanduser(str(path)))
        generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "# zfoldersize plan - generated " + generated,
            "# Safe by default: run to preview, run with -Execute to apply.",
            "param([switch]$Execute)",
            "",
            "if (-not $Execute) {",
            '    Write-Host "DRY RUN ONLY - pass -Execute to actually change files." -ForegroundColor Yellow',
            "}",
            "",
            "$ops = @(",
        ]
        op_lines = []
        for item in self.items.values():
            ps_path = str(item.path).replace("'", "''")
            ps_target = str(item.target or "").replace("'", "''")
            group = str(item.group or "").replace("'", "''")
            op_lines.append(
                "    [pscustomobject]@{"
                f"Action='{item.action}'; Path='{ps_path}'; Target='{ps_target}'; "
                f"Group='{group}'; Size={int(item.size)}; Human='{human_size(item.size)}'}}"
            )
        # PowerShell does not allow a trailing comma before the closing ")"
        # of @(...): commas separate elements only (parse error in 5.1).
        lines.append(",\n".join(op_lines))
        lines += [
            ")",
            "",
            "foreach ($op in $ops) {",
            "    if ($op.Action -eq 'delete') {",
            '        if ($Execute) {',
            "            if (Test-Path -LiteralPath $op.Path) {",
            "                Remove-Item -LiteralPath $op.Path -Recurse -Force -ErrorAction Continue",
            '                Write-Host "DELETED $($op.Path)" -ForegroundColor Red',
            "            } else { Write-Warning \"Missing: $($op.Path)\" }",
            "        } else { Write-Host \"[DRY RUN] DELETE $($op.Path) ($($op.Human))\" }",
            "    } else {",
            "        if (-not $op.Target) { Write-Warning \"No target for $($op.Path)\"; continue }",
            "        $dest = Join-Path $op.Target (Split-Path $op.Path -Leaf)",
            '        if ($Execute) {',
            "            New-Item -ItemType Directory -Force -Path $op.Target | Out-Null",
            "            if (Test-Path -LiteralPath $op.Path) {",
            "                Move-Item -LiteralPath $op.Path -Destination $dest -Force -ErrorAction Continue",
            '                Write-Host "MOVED $($op.Path) -> $dest" -ForegroundColor Cyan',
            "            } else { Write-Warning \"Missing: $($op.Path)\" }",
            "        } else { Write-Host \"[DRY RUN] MOVE $($op.Path) -> $dest\" }",
            "    }",
            "}",
            "",
            # The format expression must be parenthesized; otherwise
            # PowerShell binds -f to Write-Host's -ForegroundColor parameter.
            'Write-Host ("Done. Planned bytes: {0:N0}" -f '
            + str(int(self.total_size)) + ")",
        ]
        with open(path, "w", encoding="utf-8-sig", newline="\r\n") as handle:
            handle.write("\n".join(lines))
        return path


@dataclass
class PathStatus:
    """Existence result for one file/folder listed in a plan."""

    path: str
    action: str
    kind: str = "folder"
    exists: bool = False
    is_dir: bool = False


def check_plan_paths(plan: Plan) -> List[PathStatus]:
    """Report whether every file/folder listed in *plan* still exists.

    A quick existence check only: it does not probe locks, writability or
    destination diffs (use :func:`preflight_plan` for the full dry run).
    """
    statuses: List[PathStatus] = []
    for item in plan.items.values():
        probe = win_long_path(item.path)
        exists = os.path.exists(probe)
        statuses.append(
            PathStatus(
                path=item.path,
                action=item.action,
                kind=item.kind,
                exists=exists,
                is_dir=os.path.isdir(probe) if exists else False,
            )
        )
    return statuses


MAX_SAMPLES = 20
MAX_LOCK_PROBES = 5000
FILE_ATTRIBUTE_READONLY = 0x1
FILE_ATTRIBUTE_SYSTEM = 0x4


@dataclass
class CheckItem:
    """Result of a non-destructive preflight check for one plan item."""

    path: str
    action: str
    size: int = 0
    exists: bool = False
    target: str = ""
    destination: str = ""
    target_ready: bool = False
    same_drive: bool = False
    dest_exists: bool = False
    merge_mode: bool = False
    source_files: int = 0
    checked_files: int = 0
    locked_count: int = 0
    readonly_count: int = 0
    system_count: int = 0
    locked_samples: List[str] = field(default_factory=list)
    readonly_samples: List[str] = field(default_factory=list)
    system_samples: List[str] = field(default_factory=list)
    diff: Optional[dict] = None
    problems: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


@dataclass
class PreflightResult:
    items: List[CheckItem] = field(default_factory=list)
    checked_files: int = 0
    finished_at: str = field(default_factory=now_iso)

    @property
    def problems(self) -> List[str]:
        return [p for item in self.items for p in item.problems]

    @property
    def warnings(self) -> List[str]:
        return [w for item in self.items for w in item.warnings]

    @property
    def ok(self) -> bool:
        return not self.problems

    @property
    def move_ready_count(self) -> int:
        return sum(1 for i in self.items if i.action == "move" and i.ok)


def _sample(samples: List[str], value: str) -> None:
    if len(samples) < MAX_SAMPLES:
        samples.append(value)


def _windows_attributes(path: str) -> int:
    if os.name != "nt":
        return 0
    try:
        import ctypes

        value = ctypes.windll.kernel32.GetFileAttributesW(os.path.abspath(path))
        return int(value) if value != -1 else 0
    except Exception:  # noqa: BLE001
        return 0


def compare_paths(source: str, destination: str, *, progress=None) -> dict:
    """Compare a source tree with an existing destination of the same name.

    Returns counts and a few sample paths for files missing at the destination,
    files whose size differs, and files that exist only at the destination.
    """
    result = {
        "source_files": 0,
        "missing_count": 0,
        "mismatch_count": 0,
        "extra_count": 0,
        "missing": [],
        "mismatch": [],
    }
    source_rel_paths: set[str] = set()
    checked = 0
    for root, dirs, files in os.walk(source, onerror=lambda _e: None):
        for name in files:
            source_file = os.path.join(root, name)
            rel = os.path.relpath(source_file, source)
            source_rel_paths.add(os.path.normcase(rel))
            result["source_files"] += 1
            checked += 1
            if progress and checked % 200 == 0:
                progress(source_file, checked)
            target_file = os.path.join(destination, rel)
            if not os.path.exists(target_file):
                result["missing_count"] += 1
                _sample(result["missing"], rel)
            elif os.path.getsize(source_file) != os.path.getsize(target_file):
                result["mismatch_count"] += 1
                _sample(result["mismatch"], rel)
    for root, dirs, files in os.walk(destination, onerror=lambda _e: None):
        for name in files:
            rel = os.path.relpath(os.path.join(root, name), destination)
            if os.path.normcase(rel) not in source_rel_paths:
                result["extra_count"] += 1
    result["_checked"] = checked
    return result


def _probe_source(path: str, *, progress=None, max_probes: int = MAX_LOCK_PROBES) -> dict:
    """Check readability, locked files and system files without changing anything."""
    result = {
        "locked_count": 0, "readonly_count": 0, "system_count": 0, "checked": 0,
        "locked_samples": [], "readonly_samples": [], "system_samples": [],
        "truncated": False,
    }

    def handle(candidate: str) -> None:
        result["checked"] += 1
        if progress and result["checked"] % 250 == 0:
            progress(candidate, result["checked"])
        if result["checked"] > max_probes:
            result["truncated"] = True
            return
        attributes = _windows_attributes(candidate)
        if attributes & FILE_ATTRIBUTE_SYSTEM:
            result["system_count"] += 1
            _sample(result["system_samples"], candidate)
        if os.path.isdir(candidate):
            return
        try:
            mode = os.stat(candidate).st_mode
        except OSError:
            return
        if attributes & FILE_ATTRIBUTE_READONLY or not (mode & stat.S_IWRITE):
            result["readonly_count"] += 1
            _sample(result["readonly_samples"], candidate)
            return
        try:
            with open(candidate, "rb"):
                pass
        except OSError:
            result["problems_readable"] = result.get("problems_readable", 0) + 1
        # Opening for write detects files held exclusively by another process.
        try:
            with open(candidate, "r+b"):
                pass
        except OSError:
            result["locked_count"] += 1
            _sample(result["locked_samples"], candidate)

    if os.path.isdir(path) and not os.path.islink(path):
        for root, dirs, files in os.walk(path, onerror=lambda _e: None):
            for name in dirs:
                handle(os.path.join(root, name))
            for name in files:
                handle(os.path.join(root, name))
        handle(path)
    else:
        handle(path)
    return result


def _nearest_existing_dir(path: str) -> str:
    probe = path
    while probe:
        if os.path.isdir(probe):
            return probe
        parent = os.path.dirname(probe.rstrip(os.sep))
        if parent == probe:
            break
        probe = parent
    return ""


def preflight_plan(
    plan: Plan,
    *,
    compare: bool = True,
    progress=None,
    max_probes: int = MAX_LOCK_PROBES,
) -> PreflightResult:
    """Non-destructive dry run: verify sources, targets, locks and differences."""
    result = PreflightResult()
    for item in plan.items.values():
        check = CheckItem(path=item.path, action=item.action, size=item.size,
                          target=item.target or "")
        check.exists = os.path.exists(win_long_path(item.path))
        if not check.exists:
            check.problems.append("Source path does not exist")
            result.items.append(check)
            continue

        probe = _probe_source(item.path, progress=progress, max_probes=max_probes)
        check.checked_files = probe["checked"]
        check.locked_count = probe["locked_count"]
        check.readonly_count = probe["readonly_count"]
        check.system_count = probe["system_count"]
        check.locked_samples = probe["locked_samples"]
        check.readonly_samples = probe["readonly_samples"]
        check.system_samples = probe["system_samples"]
        check.source_files = probe["checked"]
        if probe.get("problems_readable"):
            check.problems.append(f"{probe['problems_readable']} file(s) cannot be read")
        if probe.get("truncated"):
            check.warnings.append(
                f"Checked only the first {max_probes:,} items (large folder)."
            )
        if check.locked_count:
            check.problems.append(f"{check.locked_count:,} file(s) appear locked/in use")
        if check.readonly_count:
            check.warnings.append(
                f"{check.readonly_count:,} read-only file(s) — handled automatically"
            )
        if check.system_count:
            check.warnings.append(
                f"{check.system_count:,} system/protected item(s) — may need admin rights"
            )

        if item.action == "move":
            target = item.target or ""
            check.same_drive = drive_of(item.path) == drive_of(target or item.path)
            nearest = _nearest_existing_dir(target) if target else ""
            check.target_ready = bool(nearest and os.access(nearest, os.W_OK))
            if not target:
                check.problems.append("No move target specified")
            elif not check.target_ready:
                check.problems.append(f"Target folder is not writable/creatable: {target}")
            check.destination = (
                os.path.join(target, os.path.basename(item.path.rstrip(os.sep)))
                if target else ""
            )
            check.dest_exists = bool(check.destination and os.path.exists(check.destination))
            check.merge_mode = bool(item.force_merge)
            if check.merge_mode:
                check.warnings.append(
                    "MERGE mode: only missing/different files are copied; "
                    "files found only at the destination are kept"
                )
            if check.dest_exists and compare:
                check.diff = compare_paths(item.path, check.destination, progress=progress)
                check.source_files = check.diff["source_files"]
                if check.diff["missing_count"]:
                    check.warnings.append(
                        f"{check.diff['missing_count']:,} file(s) missing at destination"
                    )
                if check.diff["mismatch_count"]:
                    check.warnings.append(
                        f"{check.diff['mismatch_count']:,} file(s) differ in size"
                    )
                if check.diff["extra_count"]:
                    check.warnings.append(
                        f"{check.diff['extra_count']:,} file(s) exist only at destination"
                    )
            if check.same_drive:
                check.warnings.append("Same drive — move will not free disk space")
        else:
            check.target_ready = True
            if not os.access(item.path, os.W_OK):
                check.warnings.append("Source folder is read-only — handled automatically")

        result.items.append(check)
        result.checked_files += check.checked_files
    return result


def load_plan(path: str) -> Plan:
    """Load a saved plan by extension (``.json`` or ``.csv``)."""
    path = os.path.abspath(os.path.expanduser(str(path)))
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        return Plan.load_json(path)
    if extension == ".csv":
        return Plan.load_csv(path)
    raise PlanError(f"Unsupported plan file type: {extension or '(none)'} (use .json or .csv)")


# -- execution -------------------------------------------------------------
def _same_file(first: str, second: str) -> bool:
    """Compare two files by size then content (up to 64 MB)."""
    try:
        left, right = os.stat(first), os.stat(second)
        if left.st_size != right.st_size:
            return False
        if left.st_size > 64 * 1024 * 1024:
            # Very large files: fall back to size + modification time.
            return int(left.st_mtime_ns) == int(right.st_mtime_ns)
        with open(first, "rb") as source, open(second, "rb") as target:
            while True:
                source_chunk = source.read(1024 * 1024)
                target_chunk = target.read(1024 * 1024)
                if source_chunk != target_chunk:
                    return False
                if not source_chunk:
                    return True
    except OSError:
        return False


def _merge_move(source: str, destination: str, log: Optional[LogCallback] = None) -> None:
    """Move *source* into an existing destination without deleting extra files.

    Only files that are missing at the destination or that differ (size or
    modification time) are copied. Files found only at the destination are
    left untouched. The source is removed after a successful copy.
    """
    _clear_readonly_tree(source)
    copied = 0
    skipped = 0
    if os.path.isdir(source) and not os.path.islink(source):
        os.makedirs(destination, exist_ok=True)
        for root, _dirs, files in os.walk(source):
            rel_root = os.path.relpath(root, source)
            dest_root = (
                destination if rel_root == os.curdir
                else os.path.join(destination, rel_root)
            )
            os.makedirs(dest_root, exist_ok=True)
            for name in files:
                src_file = os.path.join(root, name)
                dst_file = os.path.join(dest_root, name)
                if os.path.exists(dst_file) and _same_file(src_file, dst_file):
                    skipped += 1
                    continue
                if os.path.exists(dst_file):
                    _make_writable(dst_file)
                shutil.copy2(src_file, dst_file)
                copied += 1
        try:
            shutil.copystat(source, destination)
        except OSError:
            pass
        _rmtree_writable(source)
    else:
        os.makedirs(os.path.dirname(destination) or ".", exist_ok=True)
        target_file = (
            os.path.join(destination, os.path.basename(source))
            if os.path.isdir(destination) else destination
        )
        if os.path.exists(target_file) and _same_file(source, target_file):
            skipped += 1
        else:
            if os.path.exists(target_file):
                _make_writable(target_file)
            shutil.copy2(source, target_file)
            copied += 1
        _make_writable(source)
        os.remove(source)
    if log:
        log(
            f"    MERGE: copied {copied:,} changed file(s), "
            f"skipped {skipped:,} identical file(s); kept destination-only files"
        )


def _make_writable(path: str) -> None:
    """Add owner write (and execute for folders) without dropping other bits."""
    try:
        mode = os.stat(path).st_mode
        extra = stat.S_IWRITE | (stat.S_IXUSR if os.path.isdir(path) else 0)
        os.chmod(path, mode | extra)
    except OSError:
        pass


def _clear_readonly_tree(path: str) -> None:
    """Make a tree writable before moving/deleting it.

    Git object files and many backup tools mark files read-only. On Windows
    that makes ``shutil.rmtree``/``shutil.move`` fail with WinError 5.
    """
    if os.path.islink(path):
        return
    if os.path.isdir(path):
        for root, dirs, files in os.walk(path):
            for name in dirs:
                _make_writable(os.path.join(root, name))
            for name in files:
                _make_writable(os.path.join(root, name))
    _make_writable(path)


def _rmtree_writable(path: str) -> None:
    """rmtree that retries failures after clearing the read-only attribute."""

    def retry(func, failed_path, _exc):
        _make_writable(failed_path)
        func(failed_path)

    try:  # Python 3.12+
        shutil.rmtree(path, onexc=retry)
    except TypeError:  # Python 3.9-3.11
        shutil.rmtree(path, onerror=retry)


def execute_plan(
    manifest_path: str,
    *,
    execute: bool = False,
    log: Optional[LogCallback] = None,
    progress: Optional[Callable[[int, int, str], None]] = None,
) -> dict:
    """Apply a saved plan.

    ``execute=False`` (the default) is a dry run: nothing is changed.
    Deletes use recycle-bin-safe intent? No: this is permanent. The caller must
    pass ``execute=True`` explicitly, normally from a CLI with a confirmation.
    """
    emit = log or (lambda message: None)
    plan = load_plan(manifest_path)
    result = {"dry_run": not execute, "deleted": 0, "moved": 0, "failed": 0, "bytes": 0}

    total = max(1, len(plan.items))
    for index, item in enumerate(plan.items.values(), start=1):
        if progress:
            progress(index, total, item.path)
        try:
            if item.action == "delete":
                emit(f"{'[DRY RUN] ' if not execute else ''}DELETE {item.path}")
                if execute and os.path.exists(item.path):
                    _clear_readonly_tree(item.path)
                    if os.path.isdir(item.path) and not os.path.islink(item.path):
                        _rmtree_writable(item.path)
                    else:
                        try:
                            os.remove(item.path)
                        except PermissionError:
                            _make_writable(item.path)
                            os.remove(item.path)
                    result["deleted"] += 1
                    result["bytes"] += item.size
            elif item.action == "move":
                if not item.target:
                    raise PlanError(f"Move without target: {item.path}")
                dest_dir = os.path.abspath(os.path.expanduser(item.target))
                destination = os.path.join(dest_dir, os.path.basename(item.path.rstrip(os.sep)))
                emit(
                    f"{'[DRY RUN] ' if not execute else ''}MOVE {item.path} -> {destination}"
                )
                if execute and os.path.exists(item.path):
                    os.makedirs(dest_dir, exist_ok=True)
                    if item.force_merge:
                        _merge_move(item.path, destination, log=emit)
                    else:
                        _clear_readonly_tree(item.path)
                        shutil.move(item.path, destination)
                    result["moved"] += 1
                    result["bytes"] += item.size
        except Exception as exc:  # noqa: BLE001 - report and continue
            result["failed"] += 1
            emit(f"FAILED {item.path}: {exc}")

    emit(
        "Summary: "
        f"deleted={result['deleted']} moved={result['moved']} "
        f"failed={result['failed']} bytes={result['bytes']:,} "
        f"({'dry run' if not execute else 'applied'})"
    )
    return result


def iter_items(items: Iterable[PlanItem]) -> Iterable[PlanItem]:
    return sorted(items, key=lambda item: (-item.size, item.path.lower()))
