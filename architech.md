# Architecture of zfoldersize (architech.md)

**Last updated:** 2026-12-24 (Asia/Bangkok, UTC+7) · **Version:** 1.1.0  
**AI credit:** this architecture note and the v1.1.0 image-sort integration
were written with **DeepSeek V4.1 Flash 1214** (`opencode-go` /
`deepseek-v4.1-flash`). The baseline app was built earlier with Hy4 flash; see
[AI.md](AI.md).

> File name `architech.md` follows the project owner's requested spelling.
> It is the architecture document.

## 1. Big picture

zfoldersize is a Python package with a standard-library core and one optional
extension point for local AI photo sorting.

```
                 +-----------------------------+
                 |        main.py / CLI        |
                 |  zfoldersize.__main__.main  |
                 +--------------+--------------+
                                |
          +---------------------+----------------------+
          |                     |                      |
          v                     v                      v
   +-------------+      +--------------+      +----------------+
   | scanner.py  |      |  planner.py  |      |  imagesort.py  |
   | measure     |      | plan/check/  |      | optional local |
   | a folder    |      | execute      |      | photo sorting  |
   +------+------+      +------+-------+      +-------+--------+
          |                    |                      |
          v                    v                      v
   +-------------+      +--------------+      +----------------+
   | model.py    |<-----+  app.py GUI  |----->| ONNX models    |
   | tree, disk, |      |  tkinter     |      | YuNet + CLIP   |
   | plan items  |      +------+-------+      +----------------+
   +-------------+             |
          |                    v
          |             +--------------+
          +------------>| html_report  |
                        | self-contained|
                        | HTML          |
                        +--------------+
```

Invariant: the base package imports and runs with **only the Python standard
library** (plus tkinter for the GUI). `imagesort.py` itself imports with only
the standard library; its heavy imports (`cv2`, `numpy`, `onnxruntime`,
`tokenizers`, `PIL`) happen lazily inside `LocalClassifier`.

## 2. Modules

| Module | Responsibility | Key public surface |
|---|---|---|
| `zfoldersize/model.py` | Data classes: `Node`, `DiskUsage`, `ScanStats`, `ScanResult`, `MoveGroup`, `PlanItem`, `Simulation` | shared domain types |
| `zfoldersize/scanner.py` | Recursive folder measurement in a thread-safe way; long-path and Windows error handling | `scan_tree()` |
| `zfoldersize/planner.py` | Plan model, validation, JSON/CSV/PowerShell export, preflight checks, MERGE moves, execution | `Plan`, `preflight_plan()`, `execute_plan()`, `load_plan()`, `check_plan_paths()` |
| `zfoldersize/html_report.py` | Renders a single self-contained HTML report with tree, summary cards, what-if table and filter | `generate_html()`, `write_html()` |
| `zfoldersize/imagesort.py` | Optional deterministic photo classifier and safe archiver | `check_environment()`, `download_models()`, `classify_images()`, `archive_images()`, `LocalClassifier`, `summarize_manifest()`, `load_manifest()` |
| `zfoldersize/app.py` | tkinter GUI: tree, plan/check/groups/dashboard/report tabs + **Image sort (AI)** tab; background workers via `queue.Queue` | `FolderSizeApp`, `run()` |
| `zfoldersize/__main__.py` | CLI entry point; subcommands `gui`, `scan`, `apply`, `check`, `imagesort` (aliases) | `build_parser()`, `main()` |
| `zfoldersize/__init__.py` | Package version (`1.1.0`) and lazy submodule list | `__version__` |

Separate test modules: `tests/test_all.py` (core, stdlib-only) and
`tests/test_imagesort.py` (image sort logic and CLI, no models/network).

## 3. Core data flow: scan → plan → check → apply

1. **Scan** (`scanner.py` → `ScanResult`): builds a `Node` tree with logical
   sizes and counts. Symlinks/junctions are not followed unless explicitly
   requested. Long Windows paths and legacy console encodings are handled.
2. **Mark / plan** (`planner.py` → `Plan`): users mark folders for delete or move.
   A move item must reference a named `MoveGroup` with a target folder.
   Nothing is touched at this stage.
3. **Preflight** (`preflight_plan()`): read-only checks for source existence,
   target writability, locked/system/read-only files, and destination diff
   when a destination already exists. Produces `PreflightResult` and
   `CheckItem` records with a READY / NOT READY verdict.
4. **Export**: plan to JSON (`zfoldersize-plan` v1), CSV (UTF-8 BOM) or
   PowerShell (dry-run by default).
5. **Apply** (`execute_plan()`): dry run unless `execute=True`; deletes with
   `shutil.rmtree`/`os.remove` or moves with `shutil.move`; clears read-only
   flags when needed; supports MERGE (copy only missing/changed files, keep
   destination-only files). Reports per-item progress and results.

### GUI concurrency model

- All slow work (scan, preflight, apply, image-sort classify/dry-run/apply)
  runs in daemon threads.
- Workers push message tuples onto `self.q` (`queue.Queue`); the tkinter main
  thread polls every ~120 ms in `_poll_queue()` and updates widgets/message
  boxes.
- Cancellation for scan uses a `threading.Event`; image-sort jobs disable
  their buttons while running and report progress/log lines through the same
  queue.

## 4. Optional image sort pipeline

```
source folder
   │  iter_images(): .jpg .jpeg .png .webp
   │  skip .thumbnails .gs .gs_fs0 .git __pycache__
   v
LocalClassifier (lazy imports; CPU only)
   ├─ YuNet face detector (yunet.onnx) ──> face_count
   └─ CLIP ViT-B/32 quantized ONNX:
        text prompts -> text embeddings -> per-category centroid
        image (resize/crop 224, CLIP mean/std) -> vision embedding
        cosine similarity -> top-3 labels
   │
   ├─ decide_label(face_count, top3, rel):
   │     face_count > 0              -> PERSON       (kept)
   │     CLIP top-1 == PERSON        -> PERSON       (kept)
   │     screenshot filename/path    -> 07_Docs_Screens
   │     unreadable                  -> 10_Unreadable (kept)
   │     otherwise                   -> CLIP top-1
   v
manifest.jsonl  +  summary.json        (classify: read-only, writes nothing to source)
   │
   v
archive_images(manifest, source, dest, apply=False|True)
   │  validate label (safe single component) + rel (relative, no .., no drive/absolute)
   │  ensure destination resolves inside <dest>/<label>
   │  kept labels -> skip; missing source -> report
   │  size check against manifest; existing destination -> skip (no overwrite)
   │  move -> <dest>/<LABEL>/<relative path>; verify destination size
   v
journal.jsonl (optional) + per-file status list
```

### Model lifecycle

- `imagesort download [--models DIR]`: downloads from upstream HTTPS URLs to a
  temporary `.part` file, checks exact size and SHA-256, then atomically
  replaces the target. Default destination: `~/.zfoldersize/models`, overridable
  with `--models` or `ZFOLDERSIZE_MODELS`.
- `imagesort check`: reports missing optional packages (using
  `importlib.util.find_spec`, so no heavy import) and missing/invalid model
  files; optional hash verification (`--fast` skips hashes).
- Models are not in git and not in the wheel/package. See
  `THIRD_PARTY_NOTICES.md` for upstream licenses (YuNet MIT; CLIP/Xenova MIT;
  dependencies permissive).

### Why deterministic, local models?

- No cloud upload, no API keys, no generative text/audio output.
- Deterministic rules and CPU inference make behavior reproducible and easy to
  explain/audit (`manifest.jsonl` stores `reason`, `face_count`, `top3`).
- Face detection is a direct safety signal for "keep people photos"; CLIP is
  only used to sort the remaining non-person images into categories.

## 5. Safety invariants (architecture-level)

| Invariant | Where enforced |
|---|---|
| Marking/classify never modifies files | `app.py` (simulation), `imagesort.classify_images()` (write manifest/summary only) |
| No move without explicit `--apply` / GUI confirmation | `imagesort.archive_images(apply=False)` default; GUI requires a matching dry-run key before apply |
| `PERSON` and `10_Unreadable` always kept | `archive_images()` unions `DEFAULT_KEEP_LABELS` with extra `--keep` labels |
| No overwrite at destination (including race/dangling symlink) | `archive_images()` checks `os.path.lexists()`; `_safe_move_no_overwrite()` uses atomic `os.link`+unlink or `open(dst, "xb")` exclusive-create copy; `FileExistsError` -> skip_exists; core planner has explicit MERGE semantics |
| Source/destination containment and symlink/junction escape blocked | `destination_problem()` rejects dest == source/inside/containing; `_safe_relative()` + `_safe_component()`; `_path_has_link_component()`; `_is_within()` on resolved source and destination paths |
| Manifest rows cannot abort mid-run / lose the journal | label type validated before set membership; per-row errors emitted; journal opened up front and flushed per entry, closed in `finally` |
| Missing/invalid manifest size never silently bypasses verification | `_parse_expected_size()` requires non-negative integer; invalid rows become errors |
| Classify never leaves a truncated manifest | `_atomic_write_text()` writes same-folder temp files and `os.replace()` only after success; old manifest/summary survive failures |
| Only verified moves are counted as moved | `_safe_move_no_overwrite()` verifies destination size before removing source; `move` count increments only on success; journal entry emitted per outcome |
| Model content pinned fail-closed | `download_models()` size + SHA-256 checks; no unverified file is used |
| Base app has no third-party runtime dependency | module-level imports in `__main__.py`/`app.py`/`imagesort.py` use stdlib only; optional extras in `requirements-imagesort.txt` / `pyproject.toml` |
| Git never ships models or personal photos/manifests | `.gitignore` patterns + no generated files tracked |

## 6. CLI and GUI mapping

| Capability | CLI | GUI |
|---|---|---|
| Scan/report/plan | `scan`, `apply`, `check` | tree + Plan / Check / Move groups / Dashboard / Report tabs |
| Check image-sort setup | `imagesort check` | **Image sort (AI)** → Check setup |
| Download models | `imagesort download` | (CLI only; GUI reports the command if models are missing) |
| Classify photos | `imagesort classify` | 1. Classify (no moves) |
| Inspect manifest | `imagesort summary` | counts logged in tab / `.summary.json` file |
| Archive preview | `imagesort archive` (no `--apply`) | 2. Dry-run archive |
| Archive execute | `imagesort archive --apply` | 3. Apply archive… (requires previous dry run + confirmation) |

## 7. Extension points / where to change what

- **New CLI command:** add parser + handler in `zfoldersize/__main__.py`; keep
  machine JSON on stdout and human status on stderr.
- **New GUI tab:** add a `ttk.Frame` in `_build_main`, build method, and
  background worker messages handled in `_poll_queue`. Do not block the
  tkinter main thread on disk/model work.
- **New image category/prompt:** update `DEFAULT_CATEGORIES` in
  `imagesort.py`, or pass `--categories custom.json` (must include `PERSON`).
- **Different model set:** update `MODEL_FILES` (URLs, sizes, SHA-256) and
  `THIRD_PARTY_NOTICES.md`; keep `LocalClassifier` layout
  (`<models>/yunet.onnx`, `<models>/clip/...`).
- **New safety check:** validate in `archive_images()` before any filesystem
  mutation and record a journal entry; add a unit test first.

## 8. Testing & CI

- `python -m unittest discover -s tests -v` runs entirely offline with the
  standard library. Heavy dependencies/models are not needed for unit tests.
- `tests/test_imagesort.py` covers label rules, image iteration (including
  unsafe/symlink subfolders and skipping symlinked files), manifest summaries, categories validation,
  environment checks, dry-run/apply archive, forced keep defaults, extra keep
  labels, no-overwrite (including dangling symlinks and exclusive-copy
  fallback), size mismatch/missing sizes, symlink/junction and path traversal
  (including Windows-style paths), malformed label types with journal output,
  atomic classify failure preserving old manifest/summary, download success/
  cache/force and size/SHA mismatch cleanup, and CLI commands/exit codes.
- GitHub Actions CI (`.github/workflows/tests.yml`) matrix: Ubuntu + Windows,
  Python 3.10/3.12, plus Python 3.9 on Windows (minimum supported version).
- A manual end-to-end check with real ONNX models and four sample photos was
  performed during v1.1.0 development in a temporary folder (classify →
  dry-run → apply, then the temporary folder was removed); it is not part of CI
  because CI stays dependency/model-free.

## 9. Known architectural limits

- Logical sizes only; no MFT/USN journal optimization; large trees can take
  time to scan.
- Preflight sampling limit (5,000 items per folder) for lock checks.
- tkinter UI is single-window, functional styling; image-sort tab is a control
  panel/log, not a thumbnail browser.
- No undo/recycle bin; no background daemon or scheduled cleanup.
- CLIP classification quality depends on the prompt centroids and model;
  changing prompts changes category behavior. Model URLs point at upstream
  mutable branches and are updated manually if a publisher moves files.
