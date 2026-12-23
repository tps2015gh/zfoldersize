"""Command line entry point for zfoldersize.

Examples::

    python -m zfoldersize                         # launch the GUI
    python -m zfoldersize gui "E:\\Photos"
    python -m zfoldersize scan "E:\\Photos" -o report.html
    python -m zfoldersize scan "E:\\Photos" --mark-largest 10 --action delete --csv plan.csv
    python -m zfoldersize apply plan.json          # dry run
    python -m zfoldersize apply plan.json --execute
    python -m zfoldersize imagesort check
    python -m zfoldersize imagesort classify "E:\\Photos" -m manifest.jsonl -s summary.json
    python -m zfoldersize imagesort archive manifest.jsonl --source "E:\\Photos" --dest "F:\\PhotoArchive"
    python -m zfoldersize imagesort archive manifest.jsonl --source "E:\\Photos" --dest "F:\\PhotoArchive" --apply
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import List, Optional

from . import __version__
from .html_report import write_html
from .imagesort import DEFAULT_KEEP_LABELS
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


def _imagesort_progress(prefix: str):
    def callback(done: int, total: int) -> None:
        if total and (done == total or done % 25 == 0):
            print(f"{prefix} {done:,}/{total:,}", file=sys.stderr, flush=True)

    return callback


def _cmd_imagesort_check(args: argparse.Namespace) -> int:
    from . import imagesort

    status = imagesort.check_environment(args.models, verify_hashes=not args.fast)
    print(json.dumps(status, ensure_ascii=False, indent=2))
    if status["ready"]:
        print(
            f"READY: image sort models and packages are available in {status['models_dir']}",
            file=sys.stderr,
        )
        return 0
    print(
        f"NOT READY: {len(status['missing_packages'])} package(s), "
        f"{len(status['missing_models'])} model file(s) missing.",
        file=sys.stderr,
    )
    for command in status["commands"]:
        print(f"  {command}", file=sys.stderr)
    return 1


def _cmd_imagesort_download(args: argparse.Namespace) -> int:
    from . import imagesort

    state = {"last": 0.0}

    def progress(rel: str, done: int, total: int) -> None:
        now = time.monotonic()
        if done >= total or now - state["last"] >= 0.8:
            state["last"] = now
            percent = (100.0 * done / total) if total else 0.0
            print(
                f"\r[models] {rel}: {done / 1e6:6.1f}/{total / 1e6:.1f} MB ({percent:5.1f}%)",
                end="",
                file=sys.stderr,
                flush=True,
            )
            if done >= total:
                print(file=sys.stderr, flush=True)

    try:
        folder = imagesort.download_models(args.models, force=args.force, progress=progress)
    except Exception as exc:  # noqa: BLE001 - friendly CLI error
        print(file=sys.stderr)
        print(f"ERROR: model download failed: {exc}", file=sys.stderr)
        return 1
    print(f"Models ready (size + SHA-256 verified): {folder}")
    return 0


def _cmd_imagesort_classify(args: argparse.Namespace) -> int:
    from . import imagesort

    try:
        categories = imagesort.load_categories(args.categories) if args.categories else None
        subfolders = (
            [part.strip() for part in args.subfolders.split(",") if part.strip()]
            if args.subfolders
            else None
        )
        _rows, summary = imagesort.classify_images(
            args.source,
            args.manifest,
            summary_path=args.summary,
            subfolders=subfolders,
            models_dir=args.models,
            face_max_side=args.face_max_side,
            face_score=args.face_score,
            batch_size=args.batch,
            categories=categories,
            progress=None if args.quiet else _imagesort_progress("classify"),
        )
    except Exception as exc:  # noqa: BLE001 - friendly CLI error
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Manifest: {os.path.abspath(args.manifest)}", file=sys.stderr)
    if args.summary:
        print(f"Summary:  {os.path.abspath(args.summary)}", file=sys.stderr)
    return 0


def _cmd_imagesort_archive(args: argparse.Namespace) -> int:
    from . import imagesort

    keep = tuple(label.strip() for label in args.keep.split(",") if label.strip())
    try:
        result = imagesort.archive_images(
            args.manifest,
            args.source,
            args.dest,
            apply=args.apply,
            keep_labels=keep,
            journal_path=args.journal,
            progress=None if args.quiet else _imagesort_progress("archive"),
        )
    except Exception as exc:  # noqa: BLE001 - friendly CLI error
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    output = {key: value for key, value in result.items() if key != "items"}
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if not args.apply and result["counts"]["move"]:
        print("dry-run only — nothing was moved; pass --apply to move files", file=sys.stderr)
    if args.journal:
        print(f"Journal: {os.path.abspath(args.journal)}", file=sys.stderr)
    return 1 if (result["counts"]["error"] or result["counts"]["missing"]) else 0


def _cmd_imagesort_summary(args: argparse.Namespace) -> int:
    from . import imagesort

    try:
        summary = imagesort.summarize_manifest(imagesort.load_manifest(args.manifest))
    except Exception as exc:  # noqa: BLE001 - friendly CLI error
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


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

    # -- optional local image sorter (YuNet + quantized CLIP ONNX) ----------
    imagesort = sub.add_parser(
        "imagesort",
        aliases=["image-sort", "sort-images"],
        help="local AI photo sorter: keep person photos, archive non-person photos by category",
        description=(
            "Optional local deterministic image sorter. Classify photos with YuNet + "
            "quantized CLIP ONNX, then archive non-person photos into category folders. "
            "Nothing is moved by classify or by archive without --apply."
        ),
    )
    isub = imagesort.add_subparsers(dest="imagesort_command", metavar="COMMAND", required=True)

    is_check = isub.add_parser("check", help="check optional packages and model files")
    is_check.add_argument("--models", default=None, help="models folder (default: ~/.zfoldersize/models)")
    is_check.add_argument("--fast", action="store_true", help="skip SHA-256 verification (size check only)")
    is_check.set_defaults(func=_cmd_imagesort_check)

    is_download = isub.add_parser("download", help="download ONNX models (~156 MB / ~149 MiB) and verify SHA-256")
    is_download.add_argument("--models", default=None, help="models folder (default: ~/.zfoldersize/models)")
    is_download.add_argument("--force", action="store_true", help="re-download even when cached files verify")
    is_download.set_defaults(func=_cmd_imagesort_download)

    is_classify = isub.add_parser(
        "classify", help="classify images to manifest.jsonl + summary.json (moves nothing)"
    )
    is_classify.add_argument("source", help="folder containing photos")
    is_classify.add_argument("-m", "--manifest", default="manifest.jsonl",
                             help="manifest JSONL output (default: manifest.jsonl)")
    is_classify.add_argument("-s", "--summary", default="summary.json",
                             help="summary JSON output (default: summary.json)")
    is_classify.add_argument("--models", default=None,
                             help="models folder (default: ~/.zfoldersize/models)")
    is_classify.add_argument("--subfolders", default=None,
                             help="comma list, e.g. DCIM,Pictures (default: all)")
    is_classify.add_argument("--face-max-side", type=int, default=960,
                             help="max image side for YuNet face detection (default: 960)")
    is_classify.add_argument("--face-score", type=float, default=0.5,
                             help="minimum face confidence (default: 0.5)")
    is_classify.add_argument("--batch", type=int, default=16, help="CLIP batch size (default: 16)")
    is_classify.add_argument("--categories", default=None,
                             help="JSON file overriding category prompts (label -> [prompts])")
    is_classify.add_argument("-q", "--quiet", action="store_true", help="suppress progress")
    is_classify.set_defaults(func=_cmd_imagesort_classify)

    is_archive = isub.add_parser(
        "archive",
        help="move non-person photos from manifest to <dest>/<LABEL>/<relative path>",
    )
    is_archive.add_argument("manifest", help="manifest.jsonl written by classify")
    is_archive.add_argument("--source", required=True, help="folder the manifest paths are relative to")
    is_archive.add_argument("--dest", required=True,
                            help="archive root; files go to <dest>/<LABEL>/<relative path>")
    is_archive.add_argument("--apply", action="store_true",
                            help="actually move files (default: dry run, changes nothing)")
    is_archive.add_argument("--keep", default=",".join(DEFAULT_KEEP_LABELS),
                            help="extra labels to keep; PERSON and 10_Unreadable are always kept")
    is_archive.add_argument("--journal", default=None,
                            help="write per-file result journal JSONL")
    is_archive.add_argument("-q", "--quiet", action="store_true", help="suppress progress")
    is_archive.set_defaults(func=_cmd_imagesort_archive)

    is_summary = isub.add_parser("summary", help="show category counts from a manifest")
    is_summary.add_argument("manifest")
    is_summary.set_defaults(func=_cmd_imagesort_summary)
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
    commands = {
        "gui", "scan", "apply", "check",
        "imagesort", "image-sort", "sort-images",
        "-h", "--help", "--version",
    }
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
