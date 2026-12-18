# zfoldersize

[![Tests](https://github.com/tps2015gh/zfoldersize/actions/workflows/tests.yml/badge.svg)](https://github.com/tps2015gh/zfoldersize/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/tps2015gh/zfoldersize)](https://github.com/tps2015gh/zfoldersize/releases)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Repository:** https://github.com/tps2015gh/zfoldersize

**Documentation:** [GUI guide — every button, English](docs/GUI_GUIDE.md) · [คู่มือ GUI ฉบับภาษาไทย](docs/GUI_GUIDE_TH.md) · [Understanding CI / All workflows](docs/CI_WORKFLOWS.md)

An easy-to-use disk & folder size explorer — like `du` on Linux, but with a
friendly GUI, a drill-down HTML report, and a safe **what-if** delete/move
planner.

- 🔍 Scan any folder and see which subfolders use the most space
- 📄 Generate a **single self-contained HTML file** with an expandable tree
- 🧪 **Simulate** deletes/moves: see real disk free space + projected free space live
- 🗂️ Build a plan to **delete** folders or **move** folders into named groups (a move *must* have a target)
- 📤 Export the plan as **JSON**, **CSV**, or a **PowerShell script** (dry-run by default)
- 🧩 100% standard library — no `pip install` needed (tkinter ships with Python)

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

---

## Safety notes

- Marking items in the GUI **only simulates**. No file is touched.
- Size values are logical file sizes; hard links may be counted more than once.
- Fast/junction/symbolic links are **not followed** by default (avoids loops).
  Enable with `--follow-symlinks` in the CLI.
- `apply --execute` permanently deletes (`shutil.rmtree` / `os.remove`) and
  moves (`shutil.move`). There is **no undo** — review the dry-run output first.
- Moves to a target on the *same* drive do not free space; the GUI/report call
  this out explicitly.
- Read-only files (common inside `.git\objects` and backup folders) are
  handled: the tool clears the read-only flag before deleting/moving and
  retries on failure.

---

## Project structure

```
zfoldersize/
├── main.py                  # launcher
├── zfoldersize/
│   ├── __init__.py
│   ├── __main__.py          # CLI (gui / scan / apply)
│   ├── app.py               # tkinter GUI
│   ├── html_report.py       # self-contained HTML generator
│   ├── model.py             # Node, DiskUsage, PlanItem, MoveGroup, Simulation
│   ├── planner.py           # plan, validation, export, execution
│   ├── scanner.py           # recursive du engine (threaded-safe)
│   └── utils.py             # formatting helpers
├── tests/
│   └── test_all.py          # unittest suite (no third-party deps)
├── docs/
│   ├── GUI_GUIDE.md         # every button/tab, English
│   └── GUI_GUIDE_TH.md      # every button/tab, Thai
├── .github/workflows/
│   └── tests.yml            # CI on push/PR
├── requirements.txt         # stdlib only
├── pyproject.toml           # optional editable install
└── LICENSE
```

## Tests

```bat
py -m unittest discover -s tests -v
```

## Optional install

```bat
py -m pip install -e .
zfoldersize gui
```

---

## วิธีใช้แบบย่อ (Thai quick start)

```bat
py main.py
```

1. เลือกโฟลเดอร์ root แล้วกด **Scan**
2. คลิกขวาที่โฟลเดอร์ → **Mark for Delete** หรือ **Mark for Move**
   (ต้องสร้างกลุ่มพร้อม **target** ก่อนสำหรับการย้าย)
3. ดู **Live disk dashboard** เพื่อเห็นพื้นที่ว่างจริงและพื้นที่หลังแผน
4. กด `Ctrl+H` เพื่อส่งออก HTML report หรือส่งออก plan เป็น JSON/CSV/PowerShell
5. การกด mark เป็นเพียงการจำลอง — ไม่มีการลบไฟล์จนกว่าจะรัน plan ด้วย `--execute`

---

## AI model & note from the assistant

This project was built with assistance from **Hy4 flash** — provider `opencode-go`,
model id `hy4-flash` — running inside OpenCode on 2026-12-14.

### My honest opinion

**What I like**

- The separation is clean: `scanner.py` only measures, `planner.py` only plans,
  `html_report.py` only renders, and `app.py` only presents. That makes each part
  easy to test and safe to change.
- Marking is simulation by default. A user has to export or explicitly click
  **Apply now…** twice before anything is deleted or moved. For a tool that
  touches real files, that is the right default.
- The preflight/dry-run check catches the everyday failure modes: missing
  sources, unwritable targets, locked files, and "the destination already
  exists" cases. MERGE mode solves the latter without destroying extra files.
- Standard library only. No `pip install`, no virtualenv, no dependency
  headaches — important for a utility people may run on a work PC.

**Honest limitations**

- Sizes are logical file sizes. Hard links can be counted more than once, and
  sparse/compressed files will not match what Windows Explorer reports.
- The preflight probes up to 5,000 items per folder, then reports a note. A
  very large tree is sampled, not exhaustively checked for locks.
- tkinter is functional rather than beautiful, and the tree uses lazy loading,
  so re-sorting rebuilds the visible rows.
- Applying a plan is permanent — there is no undo or recycle-bin step. The
  dry run is the safety net, not the apply itself.

**What I would add next**

1. A recycle-bin option on Windows instead of permanent deletion.
2. A saved "scan snapshot" (JSON) so reports can be compared across time to
   show what grew.
3. Hash-based diff for MERGE mode, optional for small files, to catch changes
   that size+mtime misses.
4. A small settings file for default target groups and refresh interval.

I would use this tool myself for the boring but important job of finding out
why a drive is full — especially the HTML report, which is easy to hand to
someone else.

---

License: MIT. See [LICENSE](LICENSE).
