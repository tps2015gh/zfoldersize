"""Command line entry point for zfoldersize.

Examples::

    python -m zfoldersize                         # launch the GUI
    python -m zfoldersize gui "E:\\Photos"
    python -m zfoldersize scan "E:\\Photos" -o report.html
    python -m zfoldersize scan "E:\\Photos" --mark-largest 10 --action delete --csv plan.csv
    python -m zfoldersize apply plan.json          # dry run
    python -m zfoldersize apply plan.json --execute
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import List, Optional

from . import __version__
from .html_report import write_html
from .model import DiskUsage
from .planner import Plan, check_plan_paths, execute_plan, load_plan
from .scanner import scan_tree
from .utils import human_size


_progress_last_log = 0.0


def _progress(path: str, dirs: int, files: int, total_bytes: int) -> None:
    """Compact, low-overhead scan progress.

    Only a short ASCII line is written (no current path) so a long scan stays
    readable and fast. On a terminal it updates in place; when output is
    redirected it writes a line at most every 5 seconds to avoid giant logs.
    """
    global _progress_last_log
    text = f"\rScanned {dirs:,} folders / {files:,} files / {human_size(total_bytes)}"
    try:
        interactive = sys.stdout.isatty()
    except Exception:  # noqa: BLE001 - unusual/captured streams
        interactive = False
    if not interactive:
        now = time.monotonic()
        if now - _progress_last_log < 5.0:
            return
        _progress_last_log = now
        text = text.lstrip("\r") + "\n"
    try:
        print(text, end="", flush=True)
    except UnicodeEncodeError:
        # Legacy Windows consoles (e.g. cp1252) cannot encode non-ASCII
        # characters; fall back to ASCII instead of aborting the scan.
        print(text.encode("ascii", "replace").decode("ascii"), end="", flush=True)


def _cmd_gui(args: argparse.Namespace) -> int:
    from .app import run

    run(args.root or "")
    return 0


def _cmd_scan(args: argparse.Namespace) -> int:
    root = os.path.abspath(os.path.expanduser(args.root))
    if args.quiet:
        progress = None
    else:
        progress = _progress
    result = scan_tree(root, follow_symlinks=args.follow_symlinks, progress=progress)
    if not args.quiet:
        print()
    stats = result.stats
    print(f"Root:  {stats.root}")
    print(f"Size:  {human_size(stats.total_size)}")
    print(f"Items: {stats.file_count:,} files, {stats.dir_count:,} folders")
    print(f"Time:  {stats.elapsed_seconds:.2f}s")
    if stats.errors:
        print(f"Note:  {len(stats.errors):,} unreadable item(s)")

    plan = Plan(scan_root=root)
    if args.mark_largest:
        dirs = [n for n in result.root_node.iter_dirs() if n.path != stats.root]
        dirs.sort(key=lambda n: -n.size)
        if args.action == "delete":
            for node in dirs[: args.mark_largest]:
                plan.add_delete(node.path, node.size, node.kind)
        else:
            target = os.path.abspath(os.path.expanduser(args.target or ""))
            if not args.target:
                print("ERROR: --action move requires --target", file=sys.stderr)
                return 2
            group_name = args.group or "CLI target"
            plan.add_group(group_name, target)
            for node in dirs[: args.mark_largest]:
                plan.add_move(node.path, group_name, node.size, node.kind)
        print(f"Plan:  {len(plan.items):,} item(s), {human_size(plan.total_size)} marked")

    try:
        disk = DiskUsage.for_path(root)
    except OSError:
        disk = None

    if args.html:
        print(f"HTML:  {write_html(args.html, result, plan=plan, disk=disk)}")
    if args.json:
        print(f"JSON:  {plan.save_json(args.json, disk, stats.__dict__)}")
    if args.csv:
        print(f"CSV:   {plan.save_csv(args.csv)}")
    if args.ps1:
        print(f"PS1:   {plan.save_powershell(args.ps1)}")
    return 0


def _cmd_apply(args: argparse.Namespace) -> int:
    def log(message: str) -> None:
        print(message)

    result = execute_plan(args.manifest, execute=args.execute, log=log)
    return 0 if not result["failed"] else 1


def _cmd_check(args: argparse.Namespace) -> int:
    """List which files/folders in a saved plan still exist."""
    try:
        plan = load_plan(args.manifest)
    except Exception as exc:  # noqa: BLE001 - report friendly error
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    statuses = check_plan_paths(plan)
    missing = [status for status in statuses if not status.exists]
    for number, status in enumerate(statuses, start=1):
        state = "EXISTS " if status.exists else "MISSING"
        print(f"{number:>3}. {state}  {status.action.upper():<6}  {status.path}")
    print(
        f"Checked {len(statuses):,} item(s): "
        f"{len(statuses) - len(missing):,} exist, {len(missing):,} missing."
    )
    return 1 if missing else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="zfoldersize",
        description="Easy disk/folder size explorer with HTML reports and delete/move planning.",
    )
    parser.add_argument("--version", action="version", version=f"zfoldersize {__version__}")
    sub = parser.add_subparsers(dest="command")

    gui = sub.add_parser("gui", help="launch the graphical interface")
    gui.add_argument("root", nargs="?", default="", help="optional root folder to scan")
    gui.set_defaults(func=_cmd_gui)

    scan = sub.add_parser("scan", help="scan a folder and generate reports")
    scan.add_argument("root", help="folder to scan")
    scan.add_argument("-o", "--html", help="write an HTML report to this file")
    scan.add_argument("--json", help="write a JSON plan manifest")
    scan.add_argument("--csv", help="write a CSV plan list")
    scan.add_argument("--ps1", help="write a PowerShell plan (dry-run by default)")
    scan.add_argument("--mark-largest", type=int, metavar="N",
                      help="mark the N largest subfolders as a plan")
    scan.add_argument("--action", choices=("delete", "move"), default="delete")
    scan.add_argument("--group", help="group name for --action move")
    scan.add_argument("--target", help="target folder for --action move")
    scan.add_argument("--follow-symlinks", action="store_true")
    scan.add_argument("--quiet", action="store_true")
    scan.set_defaults(func=_cmd_scan)

    apply_cmd = sub.add_parser("apply", help="apply a saved JSON or CSV plan")
    apply_cmd.add_argument("manifest", help="path to a saved plan (.json or .csv)")
    apply_cmd.add_argument("--execute", action="store_true",
                           help="actually delete/move (without this: dry run only)")
    apply_cmd.set_defaults(func=_cmd_apply)

    check_cmd = sub.add_parser(
        "check", help="check whether files/folders in a saved plan still exist"
    )
    check_cmd.add_argument("manifest", help="path to a saved plan (.json or .csv)")
    check_cmd.set_defaults(func=_cmd_check)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    # Windows consoles often use a legacy encoding (e.g. cp1252) that cannot
    # represent non-ASCII paths (Thai, accented names, the em-dash, ...).
    # Replace such characters instead of crashing mid-scan.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    argv = list(sys.argv[1:] if argv is None else argv)
    commands = {"gui", "scan", "apply", "check", "-h", "--help", "--version"}
    if not argv:
        argv = ["gui"]
    elif argv[0] not in commands and not argv[0].startswith("-"):
        # Convenience: `py main.py <folder>` / `zfoldersize <folder>` means GUI.
        argv = ["gui"] + argv
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
