# AI notes — model, changes and honest opinion

**Last updated:** 2026-12-24 (Asia/Bangkok, UTC+7)  
**Project version:** zfoldersize 1.1.0

## AI model

- **Model name:** **DeepSeek V4.1 Flash 1214**
- **Provider:** `opencode-go`
- **Model ID:** `deepseek-v4.1-flash`
- **Role in this update:** implemented the optional local image sorter, its
  CLI and GUI integration, tests, packaging metadata and documentation; this
  file records the model name and its honest view of the repository/project.

### Earlier baseline credit (historical)

Version 1.0.0 (2026-12-14) was built with assistance from **Hy4 flash**
(provider `opencode-go`, model id `hy4-flash`) inside OpenCode. That original
credit is preserved here and in the README. The v1.1.0 image-sort work is by
DeepSeek V4.1 Flash 1214; the base app remains standard-library only.

## What changed in 1.1.0 (by this model)

| Area | Files | Summary |
|---|---|---|
| Image sorter core | `zfoldersize/imagesort.py` | Optional, lazily-imported ONNX classifier/archiver: YuNet face detector + quantized CLIP ViT-B/32, deterministic label rules, SHA-256 model downloader, environment check, safe archive with dry run, path-traversal guards, no-overwrite and size verification. |
| CLI | `zfoldersize/__main__.py` | New `imagesort` command (aliases `image-sort`, `sort-images`) with `check`, `download`, `classify`, `archive`, `summary`. JSON on stdout, status on stderr. |
| GUI | `zfoldersize/app.py` | New **Image sort (AI)** tab: setup check, `1. Classify (no moves)`, `2. Dry-run archive`, `3. Apply archive…`, background worker with progress/log, journal and disk refresh. |
| Packaging | `pyproject.toml`, `requirements.txt`, `requirements-imagesort.txt`, `THIRD_PARTY_NOTICES.md` | Optional `[imagesort]` extra; base stays dependency-free. Models are not redistributed; licenses/notices documented. |
| Tests | `tests/test_imagesort.py` | 42 stdlib-only tests (63 total): labels, image iteration (links skipped), manifest summary, archive dry-run/apply, keep rules, no-overwrite, size mismatch, symlink/junction and path traversal, Windows ADS/colon rejection, malformed manifest rows, atomic manifest writing, model download verification (mocked), categories, environment checks and CLI exit codes. |
| Docs | `README.md`, `README_TH.md`, `docs/GUI_GUIDE*.md`, `docs/YUNET_EXPLAINED.md`, `docs/YUNET_EXPLAINED_TH.md`, `AI.md`, `Soul.MD`, `architech.md` | English + Thai README, updated GUI guides, beginner guide explaining the YuNet YouTube video (`https://www.youtube.com/watch?v=BvaqhwGFj48`) and `yunet.onnx`, architecture/soul/AI notes with datetimes. |

## Honest opinion about this repository and project

### What is genuinely good

1. **Clear module boundaries.** `scanner.py` measures; `planner.py` plans and
   executes; `html_report.py` renders; `imagesort.py` classifies and archives;
   `app.py` presents. Each piece is independently testable and the naming is
   obvious to a new maintainer.
2. **Safety is the default, not an option.** Marking is a simulation, the
   preflight is read-only, a move requires a group with a target, image sort
   keeps `PERSON` and unreadable files in the source folder, archive defaults to
   dry run, existing destination files are never overwritten, and manifests /
   journals make operations auditable. That is the right posture for a tool
   that touches real user files.
3. **The base stays dependency-free.** A disk utility that runs with only
   Python + tkinter on a work PC is much more trustworthy than one requiring a
   virtualenv and a pile of wheels. The optional AI feature is cleanly opt-in;
   importing `zfoldersize.imagesort` still works without third-party packages.
4. **Privacy-respecting local AI.** YuNet and CLIP run on the local CPU, offline,
   deterministically, with no generative text/audio output. Model weights are
   downloaded from their publishers and verified by SHA-256, not silently
   bundled.
5. **Practical documentation and CI.** HTML report is self-contained, plan
   formats are documented with real schemas, and the test suite is runnable
   without heavy dependencies on Windows, Linux and multiple Python versions.

### Honest limitations and risks

- Logical file sizes from `os.stat` can differ from Windows Explorer due to
  hard links, sparse files or compression.
- `apply --execute` and image-sort `apply` are permanent; there is no recycle
  bin or undo. The dry run is the safety net, not a backup.
- Preflight samples at most 5,000 items per folder; it is not an exhaustive
  lock scan for huge trees.
- tkinter is functional, not polished. The image-sort tab is deliberately
  simple: it runs the pipeline and logs results in the tab; it is not a photo
  gallery/review UI.
- CLIP zero-shot classification is approximate. Signs, posters, documents,
  screenshots, low light, blur and odd angles can land in the wrong category.
  Face detection can miss tiny or profile faces and can flag faces on posters
  or screens. The rule is decisive, which is useful for automation, but it is
  not omniscient.
- Image sort adds ~156 MB (~149 MiB) of models and five optional Python packages. That is
  a real cost; it is intentionally not part of the zero-dependency core.
- The optional model URLs point at mutable upstream branches (`main`), though
  size + SHA-256 pin the exact content fail-closed. If upstream renames a file,
  the downloader must be updated.
- Repo push/publish depends on the owner's GitHub token; this document makes no
  claim about remote automation beyond what the repository workflow does.

### Who/what this project is best for

People who need to answer "what is filling this drive?" and then clean up or
move folders safely, with an HTML report they can review/share, plus an optional
way to separate personal photos from old miscellaneous images to a second drive
or SD card. It is a personal/small-team utility, not an enterprise backup or
DAM system.

### What I would add next

1. Windows recycle-bin option for deletes.
2. Optional hash-based MERGE diff for small files.
3. Saved scan snapshots to compare growth across dates.
4. An image-sort review/report page with thumbnails per category before apply.
5. Pinned upstream model URLs/commit SHAs if the model host changes.

## AI ethics / usage note

This model used deterministic local models for image decisions rather than a
generative model or cloud classifier. It deliberately did not add face
recognition/identity matching, automatic deletion, formatting, `pm clear`, or
overwriting destination files. Backups and dry runs are treated as essential.
If you use the image sorter on personal photos, review the manifest and dry-run
summary, keep a backup, and remember that automatic category labels are only
heuristic suggestions.
