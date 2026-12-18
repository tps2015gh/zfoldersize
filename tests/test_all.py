"""Stdlib-only tests: run with ``python -m unittest discover -s tests -v``."""

import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from zfoldersize.html_report import generate_html
from zfoldersize.model import DiskUsage
from zfoldersize.planner import (
    Plan,
    PlanError,
    check_plan_paths,
    execute_plan,
    load_plan,
    preflight_plan,
)
from zfoldersize.scanner import scan_tree
from zfoldersize.utils import drive_of, human_size, win_long_path


def write_file(path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(b"x" * size)


class ScannerTests(unittest.TestCase):
    def test_sizes_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_file(root / "a.bin", 100)
            write_file(root / "sub" / "b.bin", 250)
            write_file(root / "sub" / "deep" / "c.bin", 50)
            result = scan_tree(str(root))
            node = result.root_node
            self.assertEqual(node.size, 400)
            self.assertEqual(node.file_count, 3)
            self.assertEqual(node.dir_count, 2)
            self.assertEqual(node.own_size, 100)
            sub = next(c for c in node.children if c.name == "sub")
            self.assertEqual(sub.size, 300)
            self.assertEqual(sub.dir_count, 1)
            self.assertEqual(result.stats.total_size, 400)

    def test_missing_root_raises(self):
        with self.assertRaises(NotADirectoryError):
            scan_tree(os.path.join(tempfile.gettempdir(), "definitely-not-a-folder-zfs"))


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write_file(self.root / "big.bin", 1000)
        (self.root / "target").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_move_requires_destination(self):
        plan = Plan()
        with self.assertRaises(PlanError):
            plan.add_move(str(self.root / "big.bin"), "")

    def test_plan_roundtrip_and_exports(self):
        plan = Plan(scan_root=str(self.root))
        plan.add_group("Archive", str(self.root / "target"))
        plan.add_delete(str(self.root / "big.bin"), 1000)
        plan.add_move(str(self.root / "target"), "Archive", 0)
        self.assertEqual(plan.total_size, 1000)
        self.assertEqual(len(plan.validate()), 0)

        json_path = self.root / "plan.json"
        plan.save_json(str(json_path))
        loaded = Plan.load_json(str(json_path))
        self.assertEqual(len(loaded.items), 2)
        self.assertIn("Archive", loaded.groups)

        csv_path = self.root / "plan.csv"
        plan.save_csv(str(csv_path))
        text = csv_path.read_text(encoding="utf-8-sig")
        self.assertIn("delete", text)
        self.assertIn("move", text)

        ps_path = self.root / "plan.ps1"
        plan.save_powershell(str(ps_path))
        ps_text = ps_path.read_text(encoding="utf-8-sig")
        self.assertIn("param([switch]$Execute)", ps_text)
        self.assertIn("DRY RUN", ps_text)

    def test_merge_move_keeps_destination_only_files(self):
        source = self.root / "src"
        write_file(source / "a.txt", 4)
        (source / "a.txt").write_bytes(b"aaaa")
        write_file(source / "b.txt", 4)
        (source / "b.txt").write_bytes(b"bbbb")
        destination = self.root / "dst" / "src"
        write_file(destination / "a.txt", 4)
        (destination / "a.txt").write_bytes(b"AAAA")
        write_file(destination / "extra.txt", 5)

        plan = Plan()
        plan.add_group("Backup", str(self.root / "dst"))
        plan.add_move(str(source), "Backup", 8, force_merge=True)
        manifest = self.root / "merge.json"
        plan.save_json(str(manifest))
        result = execute_plan(str(manifest), execute=True)

        self.assertEqual(result["failed"], 0)
        self.assertFalse(source.exists())
        self.assertEqual((destination / "a.txt").read_bytes(), b"aaaa")
        self.assertEqual((destination / "b.txt").read_bytes(), b"bbbb")
        self.assertTrue((destination / "extra.txt").exists())

    def test_force_merge_survives_csv_roundtrip(self):
        plan = Plan()
        plan.add_group("Backup", str(self.root / "target"))
        plan.add_move(str(self.root / "big.bin"), "Backup", 1000, force_merge=True)
        csv_path = self.root / "merge.csv"
        plan.save_csv(str(csv_path))
        loaded = Plan.load_csv(str(csv_path))
        item = next(iter(loaded.items.values()))
        self.assertTrue(item.force_merge)

    def test_move_readonly_file(self):
        source = self.root / "readonly.txt"
        write_file(source, 10)
        os.chmod(source, stat.S_IREAD)
        target = self.root / "target"
        plan = Plan()
        plan.add_group("Archive", str(target))
        plan.add_move(str(source), "Archive", 10)
        manifest = self.root / "readonly.json"
        plan.save_json(str(manifest))
        result = execute_plan(str(manifest), execute=True)
        destination = target / "readonly.txt"
        os.chmod(destination, stat.S_IWRITE | stat.S_IREAD)
        self.assertEqual(result["failed"], 0)
        self.assertFalse(source.exists())
        self.assertTrue(destination.exists())

    def test_powershell_export_parses(self):
        plan = Plan()
        plan.add_delete(str(self.root / "big.bin"), 1000)
        plan.add_group("Archive", str(self.root / "target"))
        plan.add_move(str(self.root / "target"), "Archive", 1000)
        ps_path = self.root / "plan-parse.ps1"
        plan.save_powershell(str(ps_path))
        text = ps_path.read_text(encoding="utf-8-sig")
        self.assertNotIn(",\n)", text)
        if os.name == "nt" and shutil.which("powershell"):
            quoted = str(ps_path).replace("'", "''")
            check = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "$null = [scriptblock]::Create((Get-Content -Raw "
                 f"-LiteralPath '{quoted}'))"],
                capture_output=True, text=True,
            )
            self.assertEqual(check.returncode, 0, check.stderr)
            # Dry-run execution must also reach the final summary line.
            run = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ps_path)],
                capture_output=True, text=True,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("Done. Planned bytes", run.stdout)

    def test_csv_import_and_generic_loader(self):
        plan = Plan(scan_root=str(self.root))
        plan.add_group("Archive", str(self.root / "target"))
        plan.add_delete(str(self.root / "big.bin"), 1000)
        plan.add_move(str(self.root / "target"), "Archive", 0)
        csv_path = self.root / "import.csv"
        plan.save_csv(str(csv_path))

        loaded = Plan.load_csv(str(csv_path))
        self.assertEqual(len(loaded.items), 2)
        self.assertIn("Archive", loaded.groups)
        move_item = next(i for i in loaded.items.values() if i.action == "move")
        self.assertEqual(move_item.target, str(self.root / "target"))
        self.assertEqual(move_item.size, 0)

        self.assertEqual(len(load_plan(str(csv_path)).items), 2)
        unknown = self.root / "plan.txt"
        unknown.write_text("nope", encoding="utf-8")
        with self.assertRaises(PlanError):
            load_plan(str(unknown))

    def test_simulate(self):
        plan = Plan()
        plan.add_delete(str(self.root / "big.bin"), 1000)
        sim = plan.simulate()
        self.assertEqual(sim.delete_bytes, 1000)
        self.assertEqual(sim.delete_count, 1)
        self.assertEqual(sim.net_for_drive(drive_of(str(self.root))), 1000)

    def test_dry_run_does_not_delete(self):
        target = self.root / "big.bin"
        plan = Plan()
        plan.add_delete(str(target), 1000)
        manifest = self.root / "manifest.json"
        plan.save_json(str(manifest))
        result = execute_plan(str(manifest), execute=False)
        self.assertTrue(target.exists())
        self.assertEqual(result["deleted"], 0)
        self.assertTrue(result["dry_run"])


class PreflightTests(unittest.TestCase):
    def test_missing_source_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Plan()
            plan.add_delete(os.path.join(tmp, "gone"), 10)
            result = preflight_plan(plan)
            self.assertFalse(result.ok)
            self.assertIn("Source path does not exist", result.problems[0])

    def test_diff_against_existing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src"
            write_file(source / "a.txt", 100)
            write_file(source / "b.txt", 50)
            destination = root / "dst" / "src"
            write_file(destination / "a.txt", 100)
            write_file(destination / "only-here.txt", 5)

            plan = Plan()
            plan.add_group("Backup", str(root / "dst"))
            plan.add_move(str(source), "Backup", 150)
            result = preflight_plan(plan)

            self.assertTrue(result.ok)
            item = result.items[0]
            self.assertTrue(item.dest_exists)
            self.assertEqual(item.diff["missing_count"], 1)
            self.assertEqual(item.diff["mismatch_count"], 0)
            self.assertEqual(item.diff["extra_count"], 1)
            self.assertTrue(any("missing at destination" in w for w in item.warnings))

    def test_merge_mode_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src"
            write_file(source / "a.txt", 10)
            plan = Plan()
            plan.add_group("Backup", str(root / "dst"))
            plan.add_move(str(source), "Backup", 10, force_merge=True)
            item = preflight_plan(plan).items[0]
            self.assertTrue(item.merge_mode)
            self.assertTrue(any("MERGE mode" in w for w in item.warnings))

    def test_execute_reports_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "file.txt"
            write_file(target, 10)
            plan = Plan()
            plan.add_delete(str(target), 10)
            manifest = Path(tmp) / "p.json"
            plan.save_json(str(manifest))
            calls = []
            execute_plan(str(manifest), progress=lambda d, t, p: calls.append((d, t, p)))
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][:2], (1, 1))


class PlanPathCheckTests(unittest.TestCase):
    def test_check_plan_paths_reports_existing_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            keep = root / "keep.bin"
            write_file(keep, 10)
            plan = Plan()
            plan.add_delete(str(keep), 10)
            plan.add_delete(str(root / "gone.bin"), 20)
            statuses = {s.path: s for s in check_plan_paths(plan)}
            self.assertTrue(statuses[str(keep)].exists)
            self.assertFalse(statuses[str(root / "gone.bin")].exists)

    def test_cli_check_command_exit_codes(self):
        from zfoldersize.__main__ import main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            keep = root / "keep.bin"
            write_file(keep, 10)
            plan = Plan()
            plan.add_delete(str(keep), 10)
            plan.add_delete(str(root / "gone.bin"), 20)
            manifest = root / "paths.json"
            plan.save_json(str(manifest))

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["check", str(manifest)])
            self.assertEqual(code, 1)
            self.assertIn("MISSING", out.getvalue())
            self.assertIn("1 exist, 1 missing", out.getvalue())

            plan.remove(str(root / "gone.bin"))
            plan.save_json(str(manifest))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["check", str(manifest)])
            self.assertEqual(code, 0)
            self.assertIn("1 exist, 0 missing", out.getvalue())


class HtmlTests(unittest.TestCase):
    def test_report_contains_tree_and_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_file(root / "folder" / "file.bin", 2048)
            scan = scan_tree(str(root))
            plan = Plan(scan_root=str(root))
            plan.add_delete(str(root / "folder"), 2048)
            html = generate_html(scan, plan=plan, disk=DiskUsage.for_path(str(root)))
            self.assertIn("zfoldersize", html)
            self.assertIn("file.bin", html)
            self.assertIn("DELETE", html)
            self.assertIn("2.00 KB", html)
            self.assertIn("<details", html)


class CliEncodingTests(unittest.TestCase):
    def test_progress_does_not_crash_on_ascii_console(self):
        from zfoldersize import __main__ as cli

        class AsciiConsole(io.StringIO):
            def write(self, text):
                text.encode("ascii")  # mimic a legacy non-Unicode console
                return super().write(text)

        console = AsciiConsole()
        old = sys.stdout
        sys.stdout = console
        try:
            cli._progress("S:\\フォルダ\\ไฟล์.txt", 1, 2, 3)
        finally:
            sys.stdout = old
        self.assertIn("Scanned 1 folders", console.getvalue())


class LongPathTests(unittest.TestCase):
    def test_scan_handles_paths_longer_than_max_path(self):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        try:
            deep = root
            for i in range(12):
                deep = deep / (f"segment-{i:02d}-" + "x" * 14)
                os.mkdir(win_long_path(str(deep)))
            deep_file = deep / "deep-file.bin"
            with open(win_long_path(str(deep_file)), "wb") as handle:
                handle.write(b"x" * 123)

            self.assertGreater(len(str(deep_file)), 260)
            result = scan_tree(str(root))
            self.assertEqual(result.stats.errors, [])
            self.assertEqual(result.stats.file_count, 1)
            self.assertEqual(result.stats.total_size, 123)
            names = {node.name for node in result.root_node.iter_all()}
            self.assertIn("deep-file.bin", names)
        finally:
            # Prefix the root itself so Windows can delete the deep tree.
            root_path = os.path.abspath(str(root))
            extended_root = (
                "\\\\?\\" + root_path
                if os.name == "nt" and not root_path.startswith("\\\\?\\")
                else root_path
            )
            shutil.rmtree(extended_root, ignore_errors=True)
            tmp.cleanup()


class UtilsTests(unittest.TestCase):
    def test_human_size(self):
        self.assertEqual(human_size(1024), "1.00 KB")
        self.assertEqual(human_size(1536), "1.50 KB")
        self.assertEqual(human_size(0), "0 B")


if __name__ == "__main__":
    unittest.main()
