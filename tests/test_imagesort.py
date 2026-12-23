"""Stdlib-only tests for zfoldersize.imagesort (no model/network needed)."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from zfoldersize import imagesort as im


def make_manifest(path: Path, rows) -> Path:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    return path


class LabelRuleTests(unittest.TestCase):
    def test_face_always_person(self):
        self.assertEqual(
            im.decide_label(1, [("01_Food", 0.3)], "DCIM/Camera/a.jpg"),
            ("PERSON", "face:1"),
        )
        self.assertEqual(im.decide_label(3, [], "x.jpg"), ("PERSON", "face:3"))

    def test_clip_person_top1(self):
        self.assertEqual(
            im.decide_label(0, [("PERSON", 0.25), ("04_Places", 0.24)], "x.jpg"),
            ("PERSON", "clip-person"),
        )

    def test_screenshot_override(self):
        top = [("04_Places", 0.25), ("PERSON", 0.24)]
        self.assertEqual(
            im.decide_label(0, top, "Pictures/Screenshots/Screenshot_1.jpg"),
            ("07_Docs_Screens", "filename-screenshot"),
        )
        self.assertEqual(
            im.decide_label(0, top, "Pictures/x/Screenshot_2.png"),
            ("07_Docs_Screens", "filename-screenshot"),
        )
        self.assertEqual(
            im.decide_label(0, top, "DCIM/Camera/IMG_1.jpg"), ("04_Places", "clip")
        )
        # Screenshots folder at the root of the source must also match.
        self.assertEqual(
            im.decide_label(0, top, "Screenshots/foo.jpg"),
            ("07_Docs_Screens", "filename-screenshot"),
        )
        self.assertEqual(
            im.decide_label(0, top, "DCIM/Screenshot/bar.jpg"),
            ("07_Docs_Screens", "filename-screenshot"),
        )

    def test_unreadable(self):
        self.assertEqual(im.decide_label(0, [], "bad.jpg"), ("10_Unreadable", "unreadable"))


class IterImageTests(unittest.TestCase):
    def test_iter_images_skips_cache_and_non_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "DCIM" / "Camera").mkdir(parents=True)
            (root / "DCIM" / "Camera" / "a.JPG").write_bytes(b"x")
            (root / "DCIM" / "Camera" / "note.txt").write_text("x", encoding="utf-8")
            (root / "DCIM" / ".thumbnails").mkdir()
            (root / "DCIM" / ".thumbnails" / "t.jpg").write_bytes(b"x")
            (root / ".git").mkdir()
            (root / ".git" / "x.jpg").write_bytes(b"x")
            (root / "Pictures").mkdir()
            (root / "Pictures" / "b.webp").write_bytes(b"x")
            got = [rel for rel, _path in im.iter_images(root)]
            self.assertEqual(got, ["DCIM/Camera/a.JPG", "Pictures/b.webp"])
            got2 = [rel for rel, _path in im.iter_images(root, subfolders=["Pictures"])]
            self.assertEqual(got2, ["Pictures/b.webp"])

    def test_iter_missing_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                list(im.iter_images(os.path.join(tmp, "missing-dir")))

    def test_unsafe_subfolders_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "outside").mkdir()
            (root / "outside" / "x.jpg").write_bytes(b"x")
            src = root / "src"
            for bad in ("../outside", "..", "/etc", "C:/Windows", "a/../../outside"):
                with self.assertRaises(ValueError, msg=bad):
                    list(im.iter_images(src, subfolders=[bad]))

    def test_safe_nested_subfolder_and_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "DCIM" / "Camera").mkdir(parents=True)
            (root / "DCIM" / "Camera" / "a.jpg").write_bytes(b"x")
            got = [rel for rel, _p in im.iter_images(root, subfolders=["DCIM/Camera", "DCIM/Camera"])]
            self.assertEqual(got, ["DCIM/Camera/a.jpg"])

    def test_symlink_subfolder_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside"
            outside.mkdir()
            (outside / "s.jpg").write_bytes(b"secret")
            src = root / "src"
            src.mkdir()
            try:
                os.symlink(outside, src / "link", target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks not available on this platform")
            with self.assertRaises(ValueError):
                list(im.iter_images(src, subfolders=["link"]))
            # Walking the whole source must not follow links outside it.
            self.assertEqual(list(im.iter_images(src)), [])

    def test_walk_skips_symlinked_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside.jpg"
            outside.write_bytes(b"secret")
            src = root / "src"
            src.mkdir()
            (src / "ok.jpg").write_bytes(b"ok")
            try:
                os.symlink(outside, src / "linked.jpg")
            except (OSError, NotImplementedError):
                self.skipTest("symlinks not available on this platform")
            self.assertEqual([rel for rel, _p in im.iter_images(src)], ["ok.jpg"])


class ManifestSummaryTests(unittest.TestCase):
    def test_summary_counts_and_bytes(self):
        rows = [
            {"rel": "a.jpg", "size": 10, "label": "04_Places"},
            {"rel": "b.jpg", "size": 20, "label": "PERSON"},
            {"rel": "c.jpg", "size": 30, "label": "PERSON"},
            {"rel": "d.jpg", "size": 0, "label": "10_Unreadable"},
        ]
        summary = im.summarize_manifest(rows)
        self.assertEqual(summary["total"], 4)
        self.assertEqual(
            summary["counts"],
            {"04_Places": 1, "10_Unreadable": 1, "PERSON": 2},
        )
        self.assertEqual(summary["bytes_by_label"]["PERSON"], 50)
        self.assertEqual(summary["bytes_by_label"]["10_Unreadable"], 0)

    def test_load_manifest_rejects_bad_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.jsonl"
            path.write_text("{not json}\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                im.load_manifest(path)


class ArchiveTests(unittest.TestCase):
    def _setup(self, tmp):
        root = Path(tmp)
        src = root / "src"
        (src / "DCIM").mkdir(parents=True)
        (src / "Pictures").mkdir(parents=True)
        (src / "DCIM" / "a.jpg").write_bytes(b"aaaa")
        (src / "Pictures" / "b.jpg").write_bytes(b"bbbbbb")
        (src / "DCIM" / "c.jpg").write_bytes(b"cc")
        (src / "DCIM" / "d.jpg").write_bytes(b"dddddddd")
        manifest = make_manifest(
            root / "manifest.jsonl",
            [
                {"rel": "DCIM/a.jpg", "size": 4, "label": "04_Places"},
                {"rel": "Pictures/b.jpg", "size": 6, "label": "PERSON"},
                {"rel": "DCIM/c.jpg", "size": 2, "label": "07_Docs_Screens"},
                {"rel": "DCIM/d.jpg", "size": 8, "label": "10_Unreadable"},
            ],
        )
        return src, manifest

    def test_dry_run_then_apply_and_keep_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, manifest = self._setup(tmp)
            dest = Path(tmp) / "dest"
            dry = im.archive_images(manifest, src, dest, apply=False)
            self.assertEqual(dry["counts"]["move"], 2)
            self.assertEqual(dry["counts"]["skip_keep"], 2)
            self.assertTrue((src / "DCIM" / "a.jpg").exists())
            self.assertFalse((dest / "04_Places" / "DCIM" / "a.jpg").exists())

            journal = Path(tmp) / "journal.jsonl"
            res = im.archive_images(manifest, src, dest, apply=True, journal_path=journal)
            self.assertEqual(res["counts"]["move"], 2)
            self.assertEqual(res["counts"]["skip_keep"], 2)
            self.assertEqual(res["counts"]["error"], 0)
            self.assertTrue((dest / "04_Places" / "DCIM" / "a.jpg").is_file())
            self.assertTrue((dest / "07_Docs_Screens" / "DCIM" / "c.jpg").is_file())
            self.assertTrue((src / "Pictures" / "b.jpg").is_file())
            self.assertTrue((src / "DCIM" / "d.jpg").is_file())
            self.assertFalse((src / "DCIM" / "a.jpg").exists())
            self.assertFalse((src / "DCIM" / "c.jpg").exists())
            self.assertEqual((dest / "04_Places" / "DCIM" / "a.jpg").read_bytes(), b"aaaa")
            self.assertTrue(journal.exists())

    def test_default_keep_labels_always_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, manifest = self._setup(tmp)
            dest = Path(tmp) / "dest"
            res = im.archive_images(manifest, src, dest, apply=True, keep_labels=[])
            self.assertEqual(res["counts"]["move"], 2)
            self.assertEqual(res["counts"]["skip_keep"], 2)
            self.assertTrue((src / "Pictures" / "b.jpg").is_file())
            self.assertTrue((src / "DCIM" / "d.jpg").is_file())

    def test_extra_keep_label(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, manifest = self._setup(tmp)
            dest = Path(tmp) / "dest"
            res = im.archive_images(
                manifest, src, dest, apply=True, keep_labels=["07_Docs_Screens"]
            )
            self.assertEqual(res["counts"]["move"], 1)
            self.assertEqual(res["counts"]["skip_keep"], 3)
            self.assertTrue((src / "DCIM" / "c.jpg").is_file())
            self.assertFalse((src / "DCIM" / "a.jpg").exists())

    def test_never_overwrites_existing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, manifest = self._setup(tmp)
            dest = Path(tmp) / "dest"
            existing = dest / "04_Places" / "DCIM" / "a.jpg"
            existing.parent.mkdir(parents=True)
            existing.write_bytes(b"OLD!")
            res = im.archive_images(manifest, src, dest, apply=True)
            self.assertEqual(res["counts"]["skip_exists"], 1)
            self.assertEqual(existing.read_bytes(), b"OLD!")
            self.assertTrue((src / "DCIM" / "a.jpg").exists())

    def test_size_mismatch_blocks_move(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, manifest = self._setup(tmp)
            rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines()]
            rows[0]["size"] = 999
            manifest.write_text(
                "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8"
            )
            dest = Path(tmp) / "dest"
            res = im.archive_images(manifest, src, dest, apply=True)
            self.assertEqual(res["counts"]["error"], 1)
            self.assertTrue((src / "DCIM" / "a.jpg").exists())
            self.assertFalse((dest / "04_Places" / "DCIM" / "a.jpg").exists())

    def test_path_traversal_and_bad_label_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            src.mkdir()
            (root / "outside.jpg").write_bytes(b"secret")
            (src / "ok.jpg").write_bytes(b"ok")
            manifest = make_manifest(
                root / "manifest.jsonl",
                [
                    {"rel": "../outside.jpg", "size": 6, "label": "04_Places"},
                    {"rel": "ok.jpg", "size": 2, "label": "../../escape"},
                    {"rel": "ok.jpg", "size": 2, "label": "04_Places"},
                ],
            )
            dest = root / "dest"
            res = im.archive_images(manifest, src, dest, apply=True)
            self.assertEqual(res["counts"]["error"], 2)
            self.assertEqual(res["counts"]["move"], 1)
            self.assertTrue((root / "outside.jpg").exists())
            self.assertFalse((root / "outside.jpg").is_relative_to(src))
            self.assertTrue((dest / "04_Places" / "ok.jpg").is_file())
            self.assertFalse((src / "ok.jpg").exists())
            self.assertFalse((root / "escape").exists())

    def test_absolute_and_windows_traversal_paths_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            src.mkdir()
            (src / "ok.jpg").write_bytes(b"ok")
            manifest = make_manifest(
                root / "manifest.jsonl",
                [
                    {"rel": "C:/Windows/win.ini", "size": 2, "label": "04_Places"},
                    {"rel": "..\\outside.jpg", "size": 2, "label": "04_Places"},
                    {"rel": "ok.jpg", "size": 2, "label": "04_Places"},
                ],
            )
            dest = root / "dest"
            res = im.archive_images(manifest, src, dest, apply=False)
            self.assertEqual(res["counts"]["error"], 2)
            self.assertEqual(res["counts"]["move"], 1)

    def test_symlink_escape_is_rejected_and_file_stays_outside(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside"
            outside.mkdir()
            outside_file = outside / "secret.jpg"
            outside_file.write_bytes(b"secret")
            src = root / "src"
            src.mkdir()
            try:
                os.symlink(outside, src / "link", target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks not available on this platform")
            manifest = make_manifest(root / "m.jsonl", [
                {"rel": "link/secret.jpg", "size": 6, "label": "04_Places"},
            ])
            dest = root / "dest"
            res = im.archive_images(manifest, src, dest, apply=True)
            self.assertEqual(res["counts"]["error"], 1)
            self.assertEqual(res["counts"]["move"], 0)
            self.assertEqual(outside_file.read_bytes(), b"secret")
            self.assertFalse(dest.exists())

    def test_malformed_label_types_do_not_abort_and_journal_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            src.mkdir()
            (src / "a.jpg").write_bytes(b"aaaa")
            (src / "b.jpg").write_bytes(b"bbbb")
            (src / "c.jpg").write_bytes(b"cccc")
            manifest = make_manifest(root / "m.jsonl", [
                {"rel": "a.jpg", "size": 4, "label": []},
                {"rel": "b.jpg", "size": 4, "label": {}},
                {"rel": "c.jpg", "size": 4, "label": "04_Places"},
            ])
            journal = root / "journal.jsonl"
            res = im.archive_images(manifest, src, root / "dest", apply=True, journal_path=journal)
            self.assertEqual(res["counts"]["error"], 2)
            self.assertEqual(res["counts"]["move"], 1)
            self.assertTrue((src / "a.jpg").is_file())
            self.assertTrue((src / "b.jpg").is_file())
            self.assertFalse((src / "c.jpg").exists())
            records = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([r["status"] for r in records], ["error", "error", "moved"])

    def test_missing_or_invalid_size_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            src.mkdir()
            for name in ("a.jpg", "b.jpg", "c.jpg"):
                (src / name).write_bytes(b"abcd")
            manifest = make_manifest(root / "m.jsonl", [
                {"rel": "a.jpg", "label": "04_Places"},
                {"rel": "b.jpg", "size": -1, "label": "04_Places"},
                {"rel": "c.jpg", "size": 4.5, "label": "04_Places"},
            ])
            res = im.archive_images(manifest, src, root / "dest", apply=True)
            self.assertEqual(res["counts"]["error"], 3)
            self.assertEqual(res["counts"]["move"], 0)
            for name in ("a.jpg", "b.jpg", "c.jpg"):
                self.assertTrue((src / name).is_file())

    def test_missing_source_folder_and_bad_destinations_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = make_manifest(root / "m.jsonl", [])
            missing = root / "does-not-exist"
            with self.assertRaises(im.ImageSortError):
                im.archive_images(manifest, missing, root / "dest")
            src = root / "src"
            src.mkdir()
            with self.assertRaises(im.ImageSortError):
                im.archive_images(manifest, src, src)  # same
            with self.assertRaises(im.ImageSortError):
                im.archive_images(manifest, src, src / "Archive")  # inside source
            with self.assertRaises(im.ImageSortError):
                im.archive_images(manifest, src, root)  # contains source

    def test_colon_alternate_data_stream_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            src.mkdir()
            (src / "a.jpg").write_bytes(b"data")
            manifest = make_manifest(root / "m.jsonl", [
                {"rel": "a.jpg:evil", "size": 4, "label": "04_Places"},
            ])
            dest = root / "dest"
            res = im.archive_images(manifest, src, dest, apply=True)
            self.assertEqual(res["counts"]["error"], 1)
            self.assertEqual(res["counts"]["move"], 0)
            self.assertTrue((src / "a.jpg").is_file())
            self.assertFalse(dest.exists())

    def test_dangling_destination_symlink_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            src.mkdir()
            (src / "a.jpg").write_bytes(b"data")
            manifest = make_manifest(root / "m.jsonl", [
                {"rel": "a.jpg", "size": 4, "label": "04_Places"},
            ])
            dest = root / "dest"
            (dest / "04_Places").mkdir(parents=True)
            dangling = dest / "04_Places" / "a.jpg"
            try:
                os.symlink(root / "missing-target", dangling)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks not available on this platform")
            res = im.archive_images(manifest, src, dest, apply=True)
            # Either skipped as existing (lexists) or rejected as escaping symlink.
            self.assertEqual(res["counts"]["skip_exists"] + res["counts"]["error"], 1)
            self.assertEqual(res["counts"]["move"], 0)
            self.assertTrue((src / "a.jpg").is_file())
            self.assertTrue(dangling.is_symlink())
            self.assertFalse((root / "missing-target").exists())


class MoveHelperTests(unittest.TestCase):
    def test_safe_move_hardlink_and_exclusive_copy_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index in range(2):
                src = root / f"src{index}.jpg"
                dst = root / "dest" / f"dst{index}.jpg"
                src.write_bytes(b"hello-%d" % index)
                if index == 0:
                    moved = im._safe_move_no_overwrite(src, dst, 7)
                else:
                    with mock.patch.object(im.os, "link", side_effect=OSError("xdev")):
                        moved = im._safe_move_no_overwrite(src, dst, 7)
                self.assertTrue(moved)
                self.assertFalse(src.exists())
                self.assertEqual(dst.read_bytes(), b"hello-%d" % index)

    def test_safe_move_existing_destination_returns_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "a.jpg"
            dst = root / "b.jpg"
            src.write_bytes(b"new")
            dst.write_bytes(b"old")
            self.assertFalse(im._safe_move_no_overwrite(src, dst, 3))
            self.assertEqual(dst.read_bytes(), b"old")
            self.assertEqual(src.read_bytes(), b"new")

    def test_safe_move_fallback_existing_destination_returns_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "a.jpg"
            dst = root / "b.jpg"
            src.write_bytes(b"new")
            dst.write_bytes(b"old")
            with mock.patch.object(im.os, "link", side_effect=OSError("xdev")):
                self.assertFalse(im._safe_move_no_overwrite(src, dst, 3))
            self.assertEqual(dst.read_bytes(), b"old")
            self.assertEqual(src.read_bytes(), b"new")

    def test_safe_move_fallback_missing_source_creates_no_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "missing.jpg"
            dst = root / "dest" / "b.jpg"
            with mock.patch.object(im.os, "link", side_effect=OSError("xdev")):
                with self.assertRaises(FileNotFoundError):
                    im._safe_move_no_overwrite(src, dst, 3)
            self.assertFalse(dst.exists())


class CategoriesTests(unittest.TestCase):
    def test_load_categories_valid_and_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good.json"
            good.write_text(
                json.dumps({"PERSON": ["a person"], "01_Food": ["a meal"]}),
                encoding="utf-8",
            )
            cats = im.load_categories(good)
            self.assertEqual(cats["01_Food"], ["a meal"])
            missing_person = Path(tmp) / "bad1.json"
            missing_person.write_text(json.dumps({"01_Food": ["a meal"]}), encoding="utf-8")
            with self.assertRaises(im.ImageSortError):
                im.load_categories(missing_person)
            empty_prompts = Path(tmp) / "bad2.json"
            empty_prompts.write_text(json.dumps({"PERSON": []}), encoding="utf-8")
            with self.assertRaises(im.ImageSortError):
                im.load_categories(empty_prompts)
            bad_json = Path(tmp) / "bad3.json"
            bad_json.write_text("{oops", encoding="utf-8")
            with self.assertRaises(im.ImageSortError):
                im.load_categories(bad_json)
            unsafe_label = Path(tmp) / "bad4.json"
            unsafe_label.write_text(
                json.dumps({"PERSON": ["a person"], "../../evil": ["x"]}),
                encoding="utf-8",
            )
            with self.assertRaises(im.ImageSortError):
                im.load_categories(unsafe_label)


class DownloadModelsTests(unittest.TestCase):
    class FakeResponse:
        def __init__(self, chunks):
            self.chunks = list(chunks)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _size=-1):
            return self.chunks.pop(0) if self.chunks else b""

    def _meta(self, payload: bytes, sha=None):
        return {
            "fake.onnx": {
                "url": "https://example.invalid/fake.onnx",
                "size": len(payload),
                "sha256": sha or im.hashlib.sha256(payload).hexdigest(),
                "license": "test",
            }
        }

    def test_download_success_then_cache_and_force(self):
        payload = b"hello model"
        meta = self._meta(payload)
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(im, "MODEL_FILES", meta):
                calls = {"n": 0}

                def fake_urlopen(*_args, **_kwargs):
                    calls["n"] += 1
                    return self.FakeResponse([payload[:4], payload[4:]])

                with mock.patch.object(im.urllib.request, "urlopen", side_effect=fake_urlopen):
                    folder = im.download_models(tmp)
                    self.assertEqual((folder / "fake.onnx").read_bytes(), payload)
                    self.assertEqual(calls["n"], 1)
                    # Second call uses verified cache, no network.
                    im.download_models(tmp)
                    self.assertEqual(calls["n"], 1)
                    # --force downloads again.
                    im.download_models(tmp, force=True)
                    self.assertEqual(calls["n"], 2)

    def test_download_size_mismatch_cleans_part_file(self):
        meta = self._meta(b"hello", sha="0" * 64)
        meta["fake.onnx"]["size"] = 999
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(im, "MODEL_FILES", meta), mock.patch.object(
                im.urllib.request, "urlopen",
                return_value=self.FakeResponse([b"hello"]),
            ):
                with self.assertRaises(im.ImageSortError):
                    im.download_models(tmp)
            self.assertFalse((Path(tmp) / "fake.onnx").exists())
            self.assertFalse((Path(tmp) / "fake.onnx.part").exists())

    def test_download_sha_mismatch_cleans_part_file(self):
        meta = self._meta(b"hello", sha="0" * 64)
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(im, "MODEL_FILES", meta), mock.patch.object(
                im.urllib.request, "urlopen",
                return_value=self.FakeResponse([b"he", b"llo"]),
            ):
                with self.assertRaises(im.ImageSortError):
                    im.download_models(tmp)
            self.assertFalse((Path(tmp) / "fake.onnx").exists())
            self.assertFalse((Path(tmp) / "fake.onnx.part").exists())


class AtomicClassifyTests(unittest.TestCase):
    def test_failed_classify_preserves_old_manifest_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.jpg").write_bytes(b"x")
            (root / "b.jpg").write_bytes(b"y")
            manifest = root / "manifest.jsonl"
            summary = root / "summary.json"
            manifest.write_text("OLD-MANIFEST\n", encoding="utf-8")
            summary.write_text("OLD-SUMMARY", encoding="utf-8")

            class FailingClassifier:
                def __init__(self, **_kwargs):
                    pass

                def classify_paths(self, items):
                    yield {
                        "rel": items[0][0], "size": 1, "label": "04_Places",
                        "reason": "clip", "face_count": 0, "top3": [],
                    }
                    raise RuntimeError("boom in the middle")

            with mock.patch.object(im, "LocalClassifier", FailingClassifier):
                with self.assertRaises(RuntimeError):
                    im.classify_images(root, manifest, summary_path=summary)
            self.assertEqual(manifest.read_text(encoding="utf-8"), "OLD-MANIFEST\n")
            self.assertEqual(summary.read_text(encoding="utf-8"), "OLD-SUMMARY")
            leftovers = list(root.glob("*.part")) + list(root.glob(".*.part"))
            self.assertEqual(leftovers, [])


class EnvironmentTests(unittest.TestCase):
    def test_check_environment_reports_missing_models_and_packages(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(im, "missing_packages", return_value=["onnxruntime"]):
                status = im.check_environment(tmp)
            self.assertFalse(status["ready"])
            self.assertEqual(status["missing_packages"], ["onnxruntime"])
            self.assertEqual(len(status["missing_models"]), len(im.MODEL_FILES))
            self.assertIn("pip install", status["commands"][0])
            self.assertIn("imagesort download", status["commands"][1])

    def test_default_models_dir_env_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"ZFOLDERSIZE_MODELS": tmp}):
                self.assertEqual(im.default_models_dir(), Path(tmp))

    def test_model_metadata_is_pinned(self):
        self.assertEqual(set(im.MODEL_FILES), {
            "yunet.onnx",
            "clip/vision_model_quantized.onnx",
            "clip/text_model_quantized.onnx",
            "clip/tokenizer.json",
        })
        for meta in im.MODEL_FILES.values():
            self.assertTrue(meta["url"].startswith("https://"))
            self.assertEqual(len(meta["sha256"]), 64)
            self.assertGreater(meta["size"], 0)


class CliTests(unittest.TestCase):
    def test_cli_summary_and_alias(self):
        from zfoldersize.__main__ import main

        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "m.jsonl"
            make_manifest(manifest, [
                {"rel": "a.jpg", "size": 5, "label": "PERSON"},
                {"rel": "b.jpg", "size": 7, "label": "04_Places"},
            ])
            for command in ("imagesort", "image-sort", "sort-images"):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = main([command, "summary", str(manifest)])
                self.assertEqual(code, 0)
                summary = json.loads(out.getvalue())
                self.assertEqual(summary["total"], 2)
                self.assertEqual(summary["counts"]["PERSON"], 1)

    def test_cli_check_not_ready(self):
        from zfoldersize.__main__ import main

        with tempfile.TemporaryDirectory() as tmp:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(["imagesort", "check", "--models", tmp, "--fast"])
            self.assertEqual(code, 1)
            data = json.loads(out.getvalue())
            self.assertFalse(data["ready"])
            self.assertEqual(len(data["missing_models"]), 4)

    def test_cli_archive_dry_run_and_apply(self):
        from zfoldersize.__main__ import main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            src.mkdir()
            (src / "a.jpg").write_bytes(b"aaaa")
            (src / "b.jpg").write_bytes(b"bb")
            manifest = make_manifest(root / "m.jsonl", [
                {"rel": "a.jpg", "size": 4, "label": "01_Food"},
                {"rel": "b.jpg", "size": 2, "label": "PERSON"},
            ])
            dest = root / "dest"
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = main([
                    "imagesort", "archive", str(manifest), "--source", str(src),
                    "--dest", str(dest), "--quiet",
                ])
            self.assertEqual(code, 0)
            data = json.loads(out.getvalue())
            self.assertFalse(data["apply"])
            self.assertEqual(data["counts"]["move"], 1)
            self.assertTrue((src / "a.jpg").exists())

            out = io.StringIO()
            journal = root / "journal.jsonl"
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = main([
                    "imagesort", "archive", str(manifest), "--source", str(src),
                    "--dest", str(dest), "--apply", "--quiet", "--journal", str(journal),
                ])
            self.assertEqual(code, 0)
            data = json.loads(out.getvalue())
            self.assertTrue(data["apply"])
            self.assertEqual(data["counts"]["move"], 1)
            self.assertEqual(data["counts"]["skip_keep"], 1)
            self.assertTrue((dest / "01_Food" / "a.jpg").is_file())
            self.assertFalse((src / "a.jpg").exists())
            self.assertTrue((src / "b.jpg").is_file())
            self.assertTrue(journal.is_file())

    def test_cli_archive_rejects_missing_source_and_bad_destination(self):
        from zfoldersize.__main__ import main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            src.mkdir()
            manifest = make_manifest(root / "m.jsonl", [])
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                code = main([
                    "imagesort", "archive", str(manifest),
                    "--source", str(root / "missing"), "--dest", str(root / "dest"),
                ])
            self.assertEqual(code, 2)
            self.assertIn("source folder not found", err.getvalue())

            for bad_dest in (src, src / "Archive"):
                err = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    code = main([
                        "imagesort", "archive", str(manifest),
                        "--source", str(src), "--dest", str(bad_dest),
                    ])
                self.assertEqual(code, 2)
                self.assertIn("destination", err.getvalue().lower())

    def test_cli_missing_manifest_row_exits_1(self):
        from zfoldersize.__main__ import main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            src.mkdir()
            manifest = make_manifest(root / "m.jsonl", [
                {"rel": "gone.jpg", "size": 4, "label": "04_Places"},
            ])
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = main([
                    "imagesort", "archive", str(manifest),
                    "--source", str(src), "--dest", str(root / "dest"), "--quiet",
                ])
            self.assertEqual(code, 1)
            data = json.loads(out.getvalue())
            self.assertEqual(data["counts"]["missing"], 1)


if __name__ == "__main__":
    unittest.main()
