# zfoldersize — GUI guide (every button)

**Version:** 1.1.0 · **Last updated:** 2026-12-24 (Asia/Bangkok, UTC+7)  
v1.1.0 update by **DeepSeek V4.1 Flash 1214** (`opencode-go` / `deepseek-v4.1-flash`); v1.0.0 baseline by Hy4 flash (`opencode-go` / `hy4-flash`).

This guide describes every control in the desktop application.
See also [Thai version](GUI_GUIDE_TH.md).

- [Window layout](#window-layout)
- [Menu bar](#menu-bar)
- [Top toolbar](#top-toolbar)
- [Folder tree](#folder-tree)
- [Right-click menu](#right-click-menu)
- [Tab 1 — Plan (what-if)](#tab-1--plan-what-if)
- [Tab 2 — Check / dry run](#tab-2--check--dry-run)
- [Tab 3 — Move groups](#tab-3--move-groups)
- [Tab 4 — Live disk dashboard](#tab-4--live-disk-dashboard)
- [Tab 5 — Report](#tab-5--report)
- [Tab 6 — Image sort (AI)](#tab-6--image-sort-ai)
- [Status bar](#status-bar)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Typical workflows](#typical-workflows)

---

## Window layout

```
┌──────────────────────────────────────────────────────────┐
│ Menu bar: File / View / Help                             │
├──────────────────────────────────────────────────────────┤
│ Root folder: [____________] [Browse…] [Scan] [Cancel] [▓]│
│ Right-click a folder to mark it for delete/move…         │
├──────────────────────────────────────────────────────────┤
│ Folder tree (sortable columns, drill-down)               │
├──────────────────────────────────────────────────────────┤
│ Plan │ Check / dry run │ Move groups │ Dashboard │ Report │ Image sort (AI)│
├──────────────────────────────────────────────────────────┤
│ Status message                         [apply progress]  │
└──────────────────────────────────────────────────────────┘
```

The tree and the lower tabs are separated by a draggable splitter.

---

## Menu bar

### File

| Item | What it does |
|---|---|
| **Select root folder…** | Opens a folder picker. Sets the folder to scan. Press **Scan** afterwards. |
| **Scan (F5)** | Starts a background scan of the root folder. Safe to run repeatedly. |
| **Cancel scan** | Stops the current scan. Enabled only while scanning. |
| **Export HTML report… (Ctrl+H)** | Writes a self-contained HTML report (tree + what-if plan + disk summary) and asks whether to open it in your browser. |
| **Export plan as JSON… (Ctrl+S)** | Saves the marked delete/move plan as a JSON manifest — the full-fidelity format. |
| **Export plan as CSV…** | Saves a spreadsheet-friendly list: `action,path,size_bytes,size_human,group,target,force_merge`. |
| **Export plan as PowerShell…** | Saves a `.ps1` script. It is a **dry run by default**; add `-Execute` to apply. |
| **Import plan (JSON / CSV)…** | Loads a saved plan (file dialog opens on `E:\`). A dry run check starts automatically after import. |
| **Dry run check (Ctrl+D)** | Runs the read-only preflight again on the current plan. |
| **Apply CURRENT plan now… (real delete/move)** | Permanently applies the items currently in the plan. Two confirmations required. Shows live progress. |
| **Apply imported plan…** | Picks a JSON/CSV file and applies it directly without replacing the current in-app plan. Two confirmations required. |
| **Exit** | Closes the application. |

### View

| Item | What it does |
|---|---|
| **Refresh disk now** | Immediately reads disk capacity/free space for the root volume. |
| **Auto-refresh disk** | Checkbox. When enabled, disk info refreshes every N seconds (set in the Dashboard tab). |
| **Expand all** | Expands every folder branch in the tree. |
| **Collapse all** | Collapses the tree to top-level items. |

### Help

| Item | What it does |
|---|---|
| **How to use** | Short in-app walkthrough. |
| **About zfoldersize v1.1.0** | Version and dependency information (base app stdlib-only; optional image sorter needs extras/models). |

---

## Top toolbar

| Control | What it does |
|---|---|
| **Root folder** (text field) | The folder to scan. You can type/paste a path directly. |
| **Browse…** | Folder picker for the root folder; refreshes disk info. |
| **Scan** | Starts scanning. Disabled while a scan is running. |
| **Cancel** | Cancels the running scan. Enabled only during a scan. |
| **Progress bar** (indeterminate) | Spins while scanning. |

The hint below the toolbar reminds you that marking is only a simulation.

---

## Folder tree

| Column | Meaning |
|---|---|
| **Name** (`#0`) | File or folder name. The tree hierarchy lives here. |
| **Size** | Recursive size for folders; file size for files. |
| **Files** | Number of files inside (including subfolders). |
| **Subfolders** | Number of descendant folders. |
| **% of root** | Share of the scanned root's total size. |
| **Plan** | Empty, `DELETE`, or `MOVE → group`. |
| **Full path** | Full path (shortened in the middle to fit). |

Row colours: **bold** = folder, grey = file, red = marked delete, blue = marked move, orange = unreadable item.

Click any column heading to sort. Clicking the same heading again reverses the order.
Click a folder's arrow to load and show its children (lazy loading keeps large trees fast).

### Selection behaviour

- Click a row to select it; `Ctrl`/`Shift` extend the selection.
- The label above the tree shows how many items are selected and their combined size.
- If you select both a parent and its child, the child is ignored in the total to avoid double-counting.
- Double-click a row opens it in File Explorer.

---

## Right-click menu

| Item | What it does |
|---|---|
| **Mark for Delete** | Adds the selected item(s) to the plan as deletions (simulation only). |
| **Mark for Move →** | Submenu listing all move groups. Choosing one marks the selection as a move to that group's target. Disabled text appears if no groups exist. |
| **Unmark** | Removes the selected item(s) from the plan. Same as the `Delete` key. |
| **Open in File Explorer** | Opens the first selected path in Windows Explorer (`xdg-open` elsewhere). |
| **Copy full path** | Copies all selected paths to the clipboard, one per line. |
| **Expand branch** | Expands the selected branch and loads all its children. |
| **Collapse branch** | Collapses the selected branch. |

---

## Tab 1 — Plan (what-if)

This tab lists every item currently in the plan.

| Control | What it does |
|---|---|
| **Import…** | Same as File → Import plan (JSON / CSV). Starts a dry run after loading. |
| **Dry run check** | Same as `Ctrl+D`. |
| **Set MERGE** | For selected **move** rows, enables MERGE mode: moving into an existing destination copies only missing/changed files and keeps destination-only files. |
| **Clear MERGE** | Turns MERGE mode back off for the selected rows. |
| **Apply now…** | Permanently applies the current plan. Two confirmations; live progress in the status bar and Check tab. |
| **Remove selected** | Removes the selected rows from the plan. Does **not** touch files. |
| **Clear all** | Removes every item from the plan (asks first). |
| **Summary label** | Shows item count, total size and delete/move split. |
| **Plan table** | Columns: Action, Folder / file, Size, Group / target, Mode (`normal` or `MERGE`). |
| **Footer note** | Explains that delete frees space, while move only frees the source drive if the target is on another drive. |

---

## Tab 2 — Check / dry run

A **read-only** preflight for the plan. Nothing here changes files or folders.

| Control | What it does |
|---|---|
| **Run dry run check (Ctrl+D)** | Re-runs the check in a background thread. |
| **Progress bar** | Shows how many files/folders have been probed. |
| **Status label** | Current check phase and progress count. |
| **Remove problem items** | Removes from the plan every item with a blocking problem (missing source, unwritable target, locked files). Asks first. Files are untouched. |
| **Remove missing sources** | Removes only items whose source path no longer exists. Asks first. |
| **Enable MERGE on existing destinations** | Sets MERGE mode on every move item whose destination folder already exists. Useful after a diff shows extra files at the destination. |
| **Text area** | The report: verdict (`READY` / `NOT READY`), problem and note counts, then one block per item. |

### What the check verifies (per item)

- **Source** exists / missing, size, file count.
- **Target** writable or creatable, and whether it is on the same drive.
- **Destination** already exists or new.
- **Drive** same/different — same-drive moves do not free space.
- **Compare** (only if the destination exists): source file count, files missing there, files with a different size, files found only at the destination.
- **Locked / in use** files — blocking problem.
- **Read-only** files — note; handled automatically when applying.
- **System / protected** items — note; may require administrator rights.
- **MODE: MERGE** — note when enabled.

Colours: green = OK, red = problem, orange = note.

Large folders are probed up to 5,000 items; a note is added when the check is truncated.

---

## Tab 3 — Move groups

A move always needs a destination. A **group** is a named target folder.

| Control | What it does |
|---|---|
| **Group name** | Name for the group, e.g. `Archive`. |
| **Target folder** | Destination path, e.g. `E:\Archive`. Created automatically if missing when applying. |
| **Browse…** | Picks the target folder. |
| **Save group** | Creates or updates the group. Also makes it the active group. |
| **Groups list** | All saved groups, shown as `name → target`. |
| **Use selected** | Makes the highlighted group the active one and fills in its name/target above. |
| **Remove group** | Deletes the group and any plan items assigned to it. |
| **Active group** | Shows which group new moves will use. |
| **Mark selection for move** | Marks the current tree selection for a move to the active group. Shows a warning if no group is selected. |

---

## Tab 4 — Live disk dashboard

| Control | What it does |
|---|---|
| **Auto-refresh every** checkbox | Enables periodic disk refresh. |
| **Seconds spinner** | Refresh interval, 1–3600 seconds (default 5). |
| **Refresh now** | Immediate refresh. |
| **Upper bar** | Current disk usage: orange = used, green = free, with human-readable labels. |
| **Lower bar** | Same volume after applying the plan: orange = used, blue = projected free. |
| **Text area** | Live volume, marked delete/move counts and sizes, net space change on this drive, current free, projected free, per-volume effects, and note count. |

A move to the same drive shows a note that no space is actually freed.

---

## Tab 5 — Report

| Control | What it does |
|---|---|
| **Generate & open HTML report…** | Same as `Ctrl+H`. Creates one self-contained `.html` file and offers to open it in your browser. |
| **Last report** | Path of the most recently generated report. |
| **Open last report again** | Reopens that file in your browser. |

The HTML report has summary cards, a what-if table, an expandable folder tree, a name filter, and Expand all / Collapse all buttons.

---

## Tab 6 — Image sort (AI)

Optional local deterministic photo sorter (YuNet face detection + quantized
CLIP ViT-B/32 zero-shot classification). It runs offline on the CPU after the
optional packages and ~156 MB (~149 MiB) models are installed. No generative output.
New to YuNet? See [YuNet + YouTube video explained](YUNET_EXPLAINED.md) /
[คำอธิบายภาษาไทย](YUNET_EXPLAINED_TH.md).

| Control | What it does |
|---|---|
| **Source folder** | Photos to classify. Type/paste a path or **Browse…**. Can be a PC copy of a phone's `DCIM`/`Pictures`. |
| **Archive destination** | Where non-person photos are moved: `<destination>/<category>/<original relative path>`. Must differ from, not be inside, and not contain the source folder. Another drive or SD card is fine. |
| **Models folder** | ONNX model directory. Defaults to `~/.zfoldersize/models` (or env `ZFOLDERSIZE_MODELS`). |
| **Manifest file** | JSONL manifest output. Defaults to `~/.zfoldersize/last-manifest.jsonl`; a `.summary.json` and `.journal.jsonl` are written beside it. |
| **Check setup** | Checks optional packages and model files (sizes). Missing items are listed in the log with exact commands (`pip install -r requirements-imagesort.txt`, `py -m zfoldersize imagesort download`). |
| **1. Classify (no moves)** | Runs YuNet + CLIP in a background thread over `.jpg .jpeg .png .webp` (skips cache dirs), writes manifest + summary, logs counts/bytes per category. **No file is moved.** |
| **2. Dry-run archive** | Reads the manifest and reports how many files *would move*, stay (`PERSON`/`10_Unreadable`), already exist at destination, are missing, or errored. **No file is moved.** A matching dry run enables Apply; editing source, destination or manifest fields disables it again. |
| **3. Apply archive…** | Disabled until a dry run finishes with the same manifest (same content hash), source and destination. Asks for confirmation, moves non-kept images without overwriting existing destination files, writes a per-file journal, and refreshes the disk dashboard. `PERSON` and unreadable images always stay in the source. |
| **Status / progress bar** | Current phase, `done/total` counts, and a compact summary of the last result. |
| **Log area** | Setup report, category counts, dry-run/apply totals, errors and journal path. |

### Image sort safety rules in the GUI

- Classify is read-only with respect to photos; it only writes the manifest/summary (atomically: a failed run leaves old files intact).
- Destination files are never overwritten; existing ones are counted as skipped. Moves use hard-link + unlink or exclusive-create copy, not overwrite-style moves.
- Manifest rows that are absolute, contain `..`, use symlinks/junctions, escape the source/destination root, or have missing/invalid `size` are rejected as errors.
- The **Apply archive…** button is disabled until a matching dry run; editing source/dest/manifest disables it again and requires a new dry run.
- Applying is permanent (move, no undo) — review the dry run first and keep a
  backup of the source folder until you have verified the result.
- The base app remains usable without these optional packages/models.

---

## Status bar

- Left: current status message (scan progress, apply progress, import result, etc.).
- Right: determinate **apply progress bar**, showing `i/n` while applying a plan.

---

## Keyboard shortcuts

| Key | Action |
|---|---|
| `F5` | Start scan |
| `Ctrl+H` | Export HTML report |
| `Ctrl+S` | Export plan as JSON |
| `Ctrl+D` | Run dry run check |
| `Delete` (in tree) | Unmark selected items |

---

## Typical workflows

### A. Find the biggest folders
1. Browse to a root folder → **Scan**.
2. Click the **Size** heading twice to sort descending.
3. Drill down with the tree arrows.

### B. Simulate a cleanup
1. Right-click large folders → **Mark for Delete**.
2. Watch the dashboard's projected-free bar.
3. Export HTML to share the report.

### C. Move to an archive
1. **Move groups** tab → create `Archive` with target `E:\Archive` → **Save group**.
2. Right-click folders → **Mark for Move → Archive**.
3. **Dry run check** → review diff/locks.
4. If the destination already exists, click **Enable MERGE on existing destinations**.
5. **Apply now…** → confirm twice → watch progress.

### D. Clean an imported plan
1. **Import…** a JSON/CSV file from `E:\`.
2. The dry run starts automatically.
3. **Remove problem items** (or **Remove missing sources**).
4. Re-run the dry run, then **Apply now…**.

### E. Separate person photos from old photos
1. Install the optional extras and models (once):
   `py -m pip install -r requirements-imagesort.txt` then
   `py -m zfoldersize imagesort download`.
2. Open the **Image sort (AI)** tab; choose source folder (PC backup of phone
   photos), archive destination (another drive/SD card) and models folder.
3. Click **Check setup** and fix any missing package/model command shown.
4. Click **1. Classify (no moves)** → review category counts in the log.
5. Click **2. Dry-run archive** → review would-move / stay / existing / error counts.
6. Click **3. Apply archive…** → confirm. Non-person photos move into
   `<destination>/<category>/...`; `PERSON` and unreadable photos stay in source.
