# zfoldersize

[![Tests](https://github.com/tps2015gh/zfoldersize/actions/workflows/tests.yml/badge.svg)](https://github.com/tps2015gh/zfoldersize/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/tps2015gh/zfoldersize)](https://github.com/tps2015gh/zfoldersize/releases)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**English** | [ภาษาไทย (README_TH.md)](README_TH.md)

**Repository:** https://github.com/tps2015gh/zfoldersize  
**Version:** 1.1.0 · **Last updated:** 2026-12-24 (Asia/Bangkok, UTC+7)

**Documentation:** [GUI guide — English](docs/GUI_GUIDE.md) · [คู่มือ GUI ภาษาไทย](docs/GUI_GUIDE_TH.md) · [Beginner guide: YuNet + YouTube video](docs/YUNET_EXPLAINED.md) · [คู่มือมือใหม่: YuNet + วิดีโอ YouTube](docs/YUNET_EXPLAINED_TH.md) · [CI workflows](docs/CI_WORKFLOWS.md) · [AI notes](AI.md) · [Project soul](Soul.MD) · [Architecture](architech.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

An easy-to-use disk & folder size explorer — like `du` on Linux, but with a
friendly GUI, a drill-down HTML report, a safe **what-if** delete/move planner,
and an optional local AI photo sorter.

- 🔍 Scan any folder and see which subfolders use the most space
- 📄 Generate a **single self-contained HTML file** with an expandable tree
- 🧪 **Simulate** deletes/moves: see real disk free space + projected free space live
- 🗂️ Build a plan to **delete** folders or **move** folders into named groups (a move *must* have a target)
- 📤 Export the plan as **JSON**, **CSV**, or a **PowerShell script** (dry-run by default)
- 🖼️ **Image sort (AI), optional:** locally separate **PERSON** photos (kept in place) from old non-person photos and archive the rest into category folders — offline, deterministic, CPU-only, no generative output
- 🧩 Base app is 100% standard library — no `pip install` needed (tkinter ships with Python). Only the optional image sorter needs extra packages/models.

---

## Quick start

```bat
cd E:\zfoldersize
py main.py                 & rem launch the GUI
py main.py "E:\Photos"     & rem pre-fill a root folder
```

Or run the GUI without any arguments:

```bat
py -m zfoldersize
```

Requires **Python 3.9+** with tkinter (the default on Windows/macOS/Linux Python
installs). Tested with Python 3.12 on Windows.

### GUI workflow

1. **Root folder** → *Browse…* → choose a folder → **Scan** (`F5`).
2. The tree shows size, file/folder counts and % of root. Click a column
   heading to sort; click a folder arrow to drill down. Right-click →
   *Open in File Explorer* / *Copy full path*.
3. **Mark items for simulation**:
   - Right-click → **Mark for Delete** (or press `Delete` to unmark).
   - Right-click → **Mark for Move →** a group. Create groups first in the
     **Move groups** tab: give the group a name and a **target folder**.
     A move without a group/target is rejected by design.
4. Watch the **Live disk dashboard**: real disk usage refreshes automatically,
   with a second bar showing projected free space after the plan. Per-volume
   effects are listed (a move only frees the source drive when the target is on
   another drive).
5. **Export**:
   - `Ctrl+H` → self-contained HTML report (opens in your browser).
   - `Ctrl+S` → JSON plan manifest. The File menu also has CSV and PowerShell.
6. To **really** apply the plan, click **Apply now…** in the Plan tab (or
   *File → Apply CURRENT plan now…*). It asks for confirmation twice. You can
   also export JSON and apply it from the CLI or PowerShell (see below).
   Marking alone never deletes or moves anything.
7. **Optional photo cleanup:** open the **Image sort (AI)** tab and follow
   *Check setup → 1. Classify (no moves) → 2. Dry-run archive → 3. Apply
   archive…*. See [Image sort (AI)](#image-sort-ai--optional) below.

---

## Image sort (AI) — optional

This feature lives inside the same package (`zfoldersize/imagesort.py`, CLI
subcommand `imagesort`, GUI tab **Image sort (AI)**). It is designed for the
common phone/backup cleanup task: *keep photos with people in the internal
folder, move old non-person photos to an SD card/archive drive by category*.

### What it does

1. **Classify (read-only, no moves):** scan `.jpg`, `.jpeg`, `.png`, `.webp`
   under a source folder (skipping `.thumbnails`, `.gs`, `.git`, etc.) and write
   `manifest.jsonl` + `summary.json`.
   - **YuNet ONNX** face detector checks each image. Any face above the
     confidence threshold → label **`PERSON`**.
   - **Quantized CLIP ViT-B/32 ONNX** zero-shot image/text similarity gives the
     category scores. If CLIP top-1 is `PERSON`, the photo is also kept.
   - A filename/folder screenshot heuristic maps screenshots to
     `07_Docs_Screens`.
   - Unreadable images get `10_Unreadable`.
2. **Archive dry run / apply:** move every non-kept image to
   `<destination>/<LABEL>/<original relative path>` (for example
   `PhotoArchive/04_Places/DCIM/Camera/IMG_001.jpg`).
   - **`PERSON` and `10_Unreadable` always stay in the source folder.**
   - Default `archive` is a **dry run**; nothing moves without `--apply`.
   - Existing destination files are **never overwritten** (skipped + reported).
   - File size is checked against the manifest before/after each move.
   - Manifest paths that are absolute, contain `..`, use symlinks/junctions, or
     escape the source/destination root are rejected as errors.
   - Missing/invalid manifest sizes are rejected instead of moving unverified
     files; classify writes manifest/summary atomically (old files survive a
     failed/interrupted run).
   - A per-file `--journal` JSONL records moved / kept / skipped / missing / error.

Everything runs locally on the CPU and is deterministic (no randomness, no
cloud API during classification, no text/audio output). The models are
downloaded once and SHA-256 verified.

### Setup (one time)

The base app still has no dependencies. Install the optional extras only when
you want image sort:

```powershell
py -m pip install -r requirements-imagesort.txt
# or, for an editable install:
# py -m pip install -e ".[imagesort]"

# Download ~156 MB (~149 MiB) of ONNX models (size + SHA-256 verified) into
# ~/.zfoldersize/models by default:
py -m zfoldersize imagesort download
```

Or choose a model folder explicitly:

```powershell
py -m zfoldersize imagesort download --models "D:\zfoldersize-models"
```

You can also point to existing model files with `--models DIR` or set the
environment variable `ZFOLDERSIZE_MODELS`. Expected layout:

```
models/
├── yunet.onnx
└── clip/
    ├── vision_model_quantized.onnx
    ├── text_model_quantized.onnx
    └── tokenizer.json
```

Check setup any time:

```powershell
py -m zfoldersize imagesort check --models "D:\zfoldersize-models"
```

`check` prints a JSON report and exits `1` when packages/models are missing.
Add `--fast` to skip SHA-256 verification and check sizes only.

### CLI workflow

Always classify first, review the summary, dry-run the archive, then apply.

```powershell
# 1) Check packages + models
py -m zfoldersize imagesort check

# 2) Classify (no files are moved) -> manifest.jsonl + summary.json
py -m zfoldersize imagesort classify "D:\Photos" `
    --subfolders DCIM,Pictures -m manifest.jsonl -s summary.json

# 3) Review category counts/sizes
py -m zfoldersize imagesort summary manifest.jsonl

# 4) Dry run archive (nothing is moved)
py -m zfoldersize imagesort archive manifest.jsonl `
    --source "D:\Photos" --dest "E:\PhotoArchive"

# 5) Review the counts, then move for real (never overwrites existing files)
py -m zfoldersize imagesort archive manifest.jsonl `
    --source "D:\Photos" --dest "E:\PhotoArchive" `
    --apply --journal journal.jsonl
```

`image-sort` and `sort-images` are accepted as aliases of `imagesort`.

Useful options:

| Command / option | Meaning |
|---|---|
| `classify SOURCE -m FILE -s FILE` | Classify every `.jpg .jpeg .png .webp` under `SOURCE` (skips `.thumbnails`, `.gs`, `.gs_fs0`, `.git`, `__pycache__`) |
| `--subfolders DCIM,Pictures` | Restrict classification to these subfolders (default: all) |
| `--models DIR` | Models folder (default: `~/.zfoldersize/models`, or env `ZFOLDERSIZE_MODELS`) |
| `--face-max-side 960 --face-score 0.5` | YuNet resize limit and face confidence threshold |
| `--batch 16` | CLIP batch size |
| `--categories FILE` | Override category prompts with JSON (`label -> [prompts]`; must include `PERSON`) |
| `archive --keep LABEL,...` | Extra labels to keep; `PERSON` and `10_Unreadable` are always kept |
| `archive --journal FILE` | Per-file result journal (moved / would_move / keep / skip_exists / missing_source / error) |
| `download --force` | Re-download even if cached model files verify |
| `-q` / `--quiet` | Suppress progress output (`classify` and `archive`; not `check`/`download`/`summary`) |

`classify`, `summary` and `archive` print machine-readable JSON on stdout and
status lines on stderr.

### GUI workflow for image sort

Open the **Image sort (AI)** tab:

1. **Source folder** — folder with photos to classify (e.g. a PC backup of the
   phone's `DCIM` / `Pictures`).
2. **Archive destination** — where non-person photos should go; another drive
   or SD card is fine. It must differ from the source folder and must not be
   inside (or contain) the source folder.
3. **Models folder** — defaults to `~/.zfoldersize/models`; browse to your
   downloaded models if elsewhere.
4. **Manifest file** — defaults to `~/.zfoldersize/last-manifest.jsonl`; a
   matching `.summary.json` and `.journal.jsonl` are written beside it.
5. Click **Check setup**. Missing packages/models are listed with the exact
   commands to run. No terminal output is hidden from you; the setup log is in
   the tab.
6. Click **1. Classify (no moves)**. The tab shows the category counts/bytes.
   Review them; the manifest and summary are written to disk.
7. Click **2. Dry-run archive**. Review how many files *would move*, how many
   stay (`PERSON` and `10_Unreadable`), how many already exist at the
   destination, and any missing/error items. Nothing is moved in this step.
8. If the dry run looks right, click **3. Apply archive…** and confirm. The
   Apply button stays disabled until a matching dry run finishes, and editing
   the manifest, source or destination field invalidates that dry run (you must
   dry-run again). The archive moves files, writes a journal, and refreshes the
   disk dashboard.

Safety rules built into the GUI and CLI:

- Classify never moves or deletes anything.
- `PERSON` and `10_Unreadable` are always kept in the source folder.
- Dry run is mandatory before GUI apply; CLI requires `--apply`.
- Existing destination files are skipped, not overwritten.
- Manifest path traversal is rejected; archive moves files only (never deletes).
- Keep the original backup until you have verified the result. The manifest,
  summary and journal let you audit exactly what happened.

### Default categories

| Label | Typical content |
|---|---|
| `PERSON` | Selfies, portraits, groups, family — detected by YuNet or CLIP top-1; **always kept** |
| `01_Food` | Food, meals, fruit, drinks, snacks |
| `02_Animals` | Pets and other animals |
| `03_Nature_Plants` | Flowers, plants, trees, landscapes, sky |
| `04_Places` | Buildings, houses, temples, rooms, streets, landmarks |
| `05_Vehicles` | Cars, motorcycles, bicycles, buses, boats, planes |
| `06_Objects` | Gadgets, furniture, clothing, tools, household items |
| `07_Docs_Screens` | Screenshots, documents, receipts, text, chat/social screens, computer screens |
| `09_Other` | Blurry, miscellaneous or unidentifiable photos |
| `10_Unreadable` | Cannot be decoded — **always kept** |

The decision rule is deliberately simple and deterministic: face detected →
`PERSON`; screenshot filename/path → `07_Docs_Screens`; otherwise CLIP top-1.
Custom prompts can be supplied with `--categories file.json`.

### Models, privacy and limitations

- **New to YuNet / the YouTube tutorial?** Read the beginner guide
  ([English](docs/YUNET_EXPLAINED.md) · [ภาษาไทย](docs/YUNET_EXPLAINED_TH.md))
  which explains the video https://www.youtube.com/watch?v=BvaqhwGFj48,
  what `yunet.onnx` does, why it is widely used and why this project chose it.
- Models are **not redistributed** in this repository; `imagesort download`
  fetches them from their upstream publishers and verifies size + SHA-256.
  See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for licenses:
  YuNet (OpenCV Zoo) MIT © 2020 Shiqi Yu; CLIP ViT-B/32 quantized ONNX +
  tokenizer (Xenova/clip-vit-base-patch32, derived from OpenAI CLIP) MIT
  © 2021 OpenAI.
- Classification is offline/local; the only network access is the one-time
  model download. No photos or metadata are uploaded.
- CLIP zero-shot categorization is approximate. Signboards, documents, odd
  angles or blurry images can land in the wrong category. Face detection can
  miss a face at a very small size or unusual angle, and may flag a face on a
  poster/screen. Review the summary and keep the manifest/journal.
- This is not a face-recognition or identity system; it is only for personal
  photo organization. Keep backups and use the dry run before moving files.
- For Android/ADB workflows: prefer copying photos to a PC backup first, run
  image sort on the PC, then copy the archive back to the SD card/phone as
  needed. Do not format cards or use `pm clear` automatically.

---

## Command line

```bat
rem Scan and write a report
py -m zfoldersize scan "E:\Photos" -o report.html

rem Scan and auto-mark the 10 largest subfolders for deletion, export a CSV list
py -m zfoldersize scan "E:\Photos" --mark-largest 10 --action delete --csv plan.csv

rem Same, but move them into a named group (target is required)
py -m zfoldersize scan "E:\Photos" --mark-largest 10 --action move --group Archive --target "E:\Archive" --json plan.json

rem Check which plan files/folders still exist (exit code 1 if any are missing)
py -m zfoldersize check plan.json

rem Preview a saved plan (dry run, changes nothing)
py -m zfoldersize apply plan.json

rem Apply it for real
py -m zfoldersize apply plan.json --execute
```

Image sort commands are listed in [Image sort (AI)](#image-sort-ai--optional).

### Import a saved plan

In the GUI: **File → Import plan (JSON / CSV)…** or the **Import…** button in
the Plan tab. The dialog opens on `E:\` by default and accepts both formats.
Imported items appear in the plan table and dashboard; a CSV move row is
rebuilt into its group/target automatically. You can then click **Apply now…**
to really move/delete them.

From the CLI, `apply` accepts either format:

```bat
py -m zfoldersize apply plan.csv        :: dry run
py -m zfoldersize apply plan.csv --execute
```

### Dry run check / preflight

After every import the program automatically checks the plan (you can also
press **Ctrl+D**, or use the **Dry run check** button). The **Check / dry run**
tab reports, per item:

- source folder exists / is missing
- target folder is writable/creatable, and whether it is on the same drive
- locked or in-use files, read-only files (auto-handled) and system/protected files
- if the destination folder already exists: a **diff** — files missing there,
  files with a different size, and files that exist only at the destination

The verdict is **READY** or **NOT READY** with a count of blocking problems.
Nothing is changed by this check.

### Cleaning the plan and MERGE moves

The **Check / dry run** tab has action buttons:

- **Remove problem items** — removes every item whose check found a blocking
  problem (for example sources that no longer exist).
- **Remove missing sources** — removes only items whose source path is gone.
- **Enable MERGE on existing destinations** — allows moves to continue when
  the destination folder already exists. In MERGE mode only files that are
  missing or different are copied; files that exist only at the destination
  are **kept**, not overwritten or deleted. The source is removed afterwards.

You can also select rows in the **Plan** tab and use **Set MERGE** /
**Clear MERGE**. The plan table shows a `Mode` column (`normal` or `MERGE`),
and the mode is saved in JSON/CSV so it survives export and import.

### Live apply progress

When you click **Apply now…**, the actual delete/move runs in a background
thread. The status bar shows `Applying i/n: path` with a progress bar, and each
action is logged into the **Check / dry run** tab. The GUI stays responsive.

Full help:

```bat
py -m zfoldersize --help
py -m zfoldersize scan --help
py -m zfoldersize imagesort --help
```

## How to REALLY move / delete

There are three ways. All of them are permanent (no recycle bin, no undo).

**1. Directly in the GUI (easiest)**

Mark folders for move (with a group + target), then click **Apply now…** in the
**Plan (what-if)** tab. Confirm the warning dialogs. The folders are moved to
`<target>\<original folder name>` and the dashboard refreshes.

**2. From the command line (reviewable)**

```bat
py -m zfoldersize scan "E:\Photos" --mark-largest 10 --action move --group Archive --target "E:\Archive" --json plan.json

py -m zfoldersize apply plan.json        :: DRY RUN — prints what would happen, changes nothing
py -m zfoldersize apply plan.json --execute   :: REAL move/delete
```

**3. From the exported PowerShell script**

The exported `.ps1` is **safe by default**:

```powershell
.\plan.ps1                 # prints [DRY RUN] DELETE ... / [DRY RUN] MOVE ...
.\plan.ps1 -Execute        # actually applies the plan
```

---

## HTML report

`report.html` has no external dependencies. It contains:

- summary cards (total size, files, folders, disk capacity/used/free, projected free)
- a **what-if** table of every marked delete/move
- an expandable folder tree with size bars, counts and % of root
- a live **name filter** with *Expand all* / *Collapse all* buttons

Open it by double-clicking the file; it works offline.

---

## Plan file formats

**JSON manifest** (`zfoldersize-plan` v1) — the source of truth:

```json
{
  "format": "zfoldersize-plan",
  "version": 1,
  "created_at": "2026-12-14T12:00:00+07:00",
  "scan_root": "E:\\Photos",
  "groups": [{"name": "Archive", "target": "E:\\Archive", "note": ""}],
  "items": [
    {"path": "E:\\Photos\\2023-old", "action": "delete", "size": 123456789,
     "group": null, "target": null, "kind": "folder"},
    {"path": "E:\\Photos\\2022", "action": "move", "size": 987654321,
     "group": "Archive", "target": "E:\\Archive", "kind": "folder"}
  ],
  "summary": {"planned_bytes": 1111111110, "delete_count": 1, "move_count": 1},
  "disk": {"path": "E:\\", "total": 0, "used": 0, "free": 0},
  "scan_stats": {}
}
```

**CSV list** — `action,path,size_bytes,size_human,group,target,force_merge`
(UTF-8 with BOM, so Excel opens it correctly). It is fully importable: move
rows keep their group, target and MERGE flag, so JSON and CSV plans are
interchangeable.

**PowerShell** — a reviewable script with the dry-run switch described above.

**Image sort manifest** — JSON Lines, one object per image:

```json
{"rel": "DCIM/Camera/IMG_001.jpg", "size": 2062272, "label": "PERSON",
 "reason": "face:1", "face_count": 1, "top3": [["PERSON", 0.312], ["04_Places", 0.221], ["06_Objects", 0.180]]}
```

---

## Safety notes

- Marking items in the GUI **only simulates**. No file is touched.
- Size values are logical file sizes; hard links may be counted more than once.
- Fast/junction/symbolic links are **not followed** by default (avoids loops).
  Enable with `--follow-symlinks` in the CLI.
- `apply --execute` permanently deletes (`shutil.rmtree` / `os.remove`) and
  moves (`shutil.move`). There is **no undo** — review the dry-run output first.
- Image sort `archive --apply` permanently moves files (no undo) and never
  overwrites existing destination files. `PERSON` and `10_Unreadable` always
  stay in the source folder.
- Moves to a target on the *same* drive do not free space; the GUI/report call
  this out explicitly.
- Read-only files (common inside `.git\objects` and backup folders) are
  handled: the tool clears the read-only flag before deleting/moving and
  retries on failure.
- Never share your model folder or backups as if they were source code; photos
  and manifests contain personal paths. The optional ONNX weights are ignored
  by git and are not part of this repository.

---

## Project structure

```
zfoldersize/
├── main.py                  # launcher
├── zfoldersize/
│   ├── __init__.py
│   ├── __main__.py          # CLI (gui / scan / apply / check / imagesort)
│   ├── app.py               # tkinter GUI (includes Image sort tab)
│   ├── html_report.py       # self-contained HTML generator
│   ├── imagesort.py         # optional local ONNX photo sorter (stdlib-safe import)
│   ├── model.py             # Node, DiskUsage, PlanItem, MoveGroup, Simulation
│   ├── planner.py           # plan, validation, export, execution
│   ├── scanner.py           # recursive du engine (threaded-safe)
│   └── utils.py             # formatting helpers
├── tests/
│   ├── test_all.py          # core unittest suite (no third-party deps)
│   └── test_imagesort.py    # image sort logic/CLI tests (no models/network)
├── docs/
│   ├── GUI_GUIDE.md         # every button/tab, English
│   └── GUI_GUIDE_TH.md      # every button/tab, Thai
├── .github/workflows/
│   └── tests.yml            # CI on push/PR
├── requirements.txt         # stdlib only (base app)
├── requirements-imagesort.txt # optional deps for image sort
├── pyproject.toml           # optional editable install + [imagesort] extra
├── AI.md                    # AI model credit, date and honest project notes
├── Soul.MD                  # project principles / safety soul
├── architech.md             # architecture and data flow
├── THIRD_PARTY_NOTICES.md   # model/dependency licenses
├── README.md                # English README
├── README_TH.md             # Thai README
└── LICENSE                  # MIT
```

## Tests

```bat
py -m unittest discover -s tests -v
```

CI runs the stdlib-only suite on Ubuntu and Windows with Python 3.10/3.12 and
also checks the minimum Python 3.9 on Windows. No models or network access are
needed for tests. Image sort has 40 additional unit/CLI tests (61 tests total)
covering labels, archive dry-run/apply, keep rules, no-overwrite, symlink/path
traversal, malformed manifests, atomic manifest writing, model download
verification and CLI exit codes. A manual end-to-end classification test with
real ONNX models and sample photos was performed in a temporary folder (removed
afterwards); repeating that check is recommended before moving a large
collection.

## Optional install

```bat
py -m pip install -e .
zfoldersize gui

rem With the optional image sorter dependencies:
py -m pip install -e ".[imagesort]"
py -m zfoldersize imagesort download
```

---

## AI model & note from the assistant

**Last updated:** 2026-12-24 (Asia/Bangkok, UTC+7) · **Version:** 1.1.0

- **AI model that made this update:** **DeepSeek V4.1 Flash 1214**
  (`opencode-go` / `deepseek-v4.1-flash`).
- **What this update added:** optional local deterministic image sorter
  (`zfoldersize/imagesort.py`), CLI subcommand `imagesort` (check / download /
  classify / summary / archive), GUI **Image sort (AI)** tab with setup check,
  classify, dry-run and apply; optional dependency list; tests; third-party
  notices; Thai/English docs; `AI.md`, `Soul.MD` and `architech.md`.
- **Older baseline note (v1.0.0, 2026-12-14):** the original project was built
  with assistance from **Hy4 flash** (`opencode-go`, model id `hy4-flash`) in
  OpenCode. That note and the original design still stand; the image sorter is
  an additive optional feature and the base app remains stdlib-only.

### Honest opinion about this repository / project

**What I like:** the separation is clean and practical. `scanner.py` only
measures, `planner.py` only plans, `html_report.py` only renders, `imagesort.py`
only classifies/archives photos, and `app.py` presents everything. Safety is a
first-class default: marking is a simulation, preflight is read-only, moves
need a group + target, image sort keeps `PERSON` and unreadable files in place,
dry-run comes before apply, existing files are never overwritten, and manifests
/ journals make every operation auditable. Keeping the base app dependency-free
is a real advantage for a utility people may run on a work PC.

**Honest limitations:** sizes are logical and hard links/sparse/compressed files
can differ from Windows Explorer; `apply --execute` and image sort `--apply`
have no undo/recycle bin; preflight samples at most 5,000 items per folder; the
tkinter GUI is functional rather than visually polished; CLIP zero-shot
classification is approximate and can confuse signs, documents, posters and
odd angles; face detection can miss tiny/profile faces or flag a poster. The
image sorter's extra packages and ~156 MB (~149 MiB) of models are a deliberate opt-in —
not part of the zero-dependency core.

**What I would add next:** a Windows recycle-bin option for deletes, optional
hash-based MERGE diff, saved scan snapshots to compare growth over time, and an
image-sort report HTML with per-category thumbnails/review UI. For a tool that
touches real files, the dry-run-first philosophy is the right one.

Full model note and opinion: [AI.md](AI.md).

---

License: MIT. See [LICENSE](LICENSE). Third-party model/dependency notices:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
