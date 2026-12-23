"""Tkinter GUI for zfoldersize.

Run with ``python -m zfoldersize gui [root]`` or ``python main.py [root]``.
All scanning happens in a worker thread; the GUI never blocks.
"""

from __future__ import annotations

import os
import pathlib
import queue
import tempfile
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional

from . import __version__, imagesort
from .html_report import write_html
from .model import DiskUsage, Node, PlanItem, ScanResult
from .planner import (
    Plan, PlanError, PreflightResult, execute_plan, load_plan, preflight_plan,
)
from .scanner import ScanCancelled, scan_tree
from .utils import drive_of, human_size, percent, short_path, timestamp_slug

DELETE_COLOR = "#c93446"
MOVE_COLOR = "#1668c4"
ERROR_COLOR = "#a86a00"


class FolderSizeApp(tk.Tk):
    def __init__(self, root_path: str = "") -> None:
        super().__init__()
        self.title(f"zfoldersize v{__version__} — folder & disk size explorer")
        self.geometry("1280x820")
        self.minsize(980, 640)

        self.scan_result: Optional[ScanResult] = None
        self.plan = Plan()
        self.disk: Optional[DiskUsage] = None
        self.last_html: Optional[str] = None
        self.last_preflight: Optional[PreflightResult] = None

        self.node_by_path: dict[str, Node] = {}
        self.iid_to_node: dict[str, Node] = {}
        self.node_to_iid: dict[str, str] = {}
        self.populated: set[str] = set()
        self.sort_key = "size"
        self.sort_desc = True
        self.selected_group = tk.StringVar(value="")

        self.q: queue.Queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.scanning = False
        self.applying = False
        self.preflight_running = False
        self._after_poll: Optional[str] = None
        self._after_disk: Optional[str] = None

        self.root_var = tk.StringVar(value=os.path.abspath(os.path.expanduser(root_path)) if root_path else "")
        self.status_var = tk.StringVar(value="Ready — choose a root folder, then click Scan.")
        self.selection_var = tk.StringVar(value="Selection: none")
        self.plan_summary_var = tk.StringVar(value="Plan: 0 items")
        self.auto_refresh = tk.BooleanVar(value=True)
        self.refresh_seconds = tk.IntVar(value=5)
        self.group_name_var = tk.StringVar()
        self.group_target_var = tk.StringVar()

        self.imagesorting = False
        self.imagesort_manifest_path: Optional[str] = None
        self.imagesort_last_dryrun: Optional[dict] = None
        self.imagesort_source_var = tk.StringVar(value=self.root_var.get())
        self.imagesort_dest_var = tk.StringVar(value="")
        self.imagesort_models_var = tk.StringVar(value=str(imagesort.default_models_dir()))
        self.imagesort_manifest_var = tk.StringVar(value=str(imagesort.default_manifest_path()))
        self.imagesort_summary_var = tk.StringVar(value="No image sort run yet.")
        self.imagesort_state_var = tk.StringVar(value="Setup not checked yet.")

        self._build_menu()
        self._build_top()
        self._build_main()
        self._build_status()
        self.imagesort_check_setup(quiet=True)
        self._wire_events()

        self._refresh_disk()
        self._schedule_poll()
        self._update_all()

    # ------------------------------------------------------------------ UI
    def _build_menu(self) -> None:
        menubar = tk.Menu(self)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Select root folder…", command=self.browse_root)
        file_menu.add_command(label="Scan (F5)", command=self.start_scan)
        file_menu.add_command(label="Cancel scan", command=self.cancel_scan)
        file_menu.add_separator()
        file_menu.add_command(label="Export HTML report… (Ctrl+H)", command=self.export_html)
        file_menu.add_command(label="Export plan as JSON… (Ctrl+S)", command=self.export_plan_json)
        file_menu.add_command(label="Export plan as CSV…", command=self.export_plan_csv)
        file_menu.add_command(label="Export plan as PowerShell…", command=self.export_plan_ps)
        file_menu.add_separator()
        file_menu.add_command(label="Import plan (JSON / CSV)…", command=self.import_plan)
        file_menu.add_command(label="Dry run check (Ctrl+D)", command=self.start_preflight)
        file_menu.add_command(label="Apply CURRENT plan now… (real delete/move)",
                              command=self.apply_current_plan)
        file_menu.add_command(label="Apply imported plan…", command=self.apply_plan_dialog)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.destroy)
        menubar.add_cascade(label="File", menu=file_menu)

        view_menu = tk.Menu(menubar, tearoff=0)
        view_menu.add_command(label="Refresh disk now", command=self._refresh_disk)
        view_menu.add_checkbutton(label="Auto-refresh disk", variable=self.auto_refresh,
                                  command=self._schedule_disk_refresh)
        view_menu.add_separator()
        view_menu.add_command(label="Expand all", command=self.expand_all)
        view_menu.add_command(label="Collapse all", command=self.collapse_all)
        menubar.add_cascade(label="View", menu=view_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="How to use", command=self.show_help)
        help_menu.add_command(label=f"About zfoldersize v{__version__}", command=self.show_about)
        menubar.add_cascade(label="Help", menu=help_menu)
        self.config(menu=menubar)

    def _build_top(self) -> None:
        top = ttk.Frame(self, padding=(10, 8))
        top.pack(side="top", fill="x")
        ttk.Label(top, text="Root folder:").pack(side="left", padx=(0, 6))
        self.root_entry = ttk.Entry(top, textvariable=self.root_var, width=72)
        self.root_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(top, text="Browse…", command=self.browse_root).pack(side="left", padx=(0, 6))
        self.scan_btn = ttk.Button(top, text="Scan", command=self.start_scan)
        self.scan_btn.pack(side="left", padx=(0, 6))
        self.cancel_btn = ttk.Button(top, text="Cancel", command=self.cancel_scan, state="disabled")
        self.cancel_btn.pack(side="left", padx=(0, 10))
        self.progress = ttk.Progressbar(top, mode="indeterminate", length=150)
        self.progress.pack(side="left", padx=(0, 10))

        hint = ttk.Label(
            self,
            text="Right-click a folder to mark it for delete / move. "
                 "Marks are a simulation only — nothing changes until you apply an exported plan.",
            foreground="#66738c",
            padding=(12, 0, 12, 6),
        )
        hint.pack(side="top", fill="x")

    def _build_main(self) -> None:
        paned = ttk.PanedWindow(self, orient="vertical")
        paned.pack(side="top", fill="both", expand=True, padx=10, pady=(0, 6))

        # -- tree pane
        tree_frame = ttk.Frame(paned)
        tree_head = ttk.Frame(tree_frame)
        tree_head.pack(fill="x")
        ttk.Label(tree_head, textvariable=self.selection_var, font=("Segoe UI", 9, "bold")).pack(
            side="left", pady=(0, 4)
        )
        ttk.Label(tree_head, text="  (largest first; click a column to re-sort)",
                  foreground="#66738c").pack(side="left", pady=(0, 4))

        tree_body = ttk.Frame(tree_frame)
        tree_body.pack(fill="both", expand=True)
        columns = ("size", "files", "dirs", "pct", "action", "path")
        self.tree = ttk.Treeview(tree_body, columns=columns, show="tree headings",
                                 selectmode="extended")
        self.tree.heading("#0", text="Name", command=lambda: self._sort_by("name"))
        self.tree.heading("size", text="Size", command=lambda: self._sort_by("size"))
        self.tree.heading("files", text="Files", command=lambda: self._sort_by("files"))
        self.tree.heading("dirs", text="Subfolders", command=lambda: self._sort_by("dirs"))
        self.tree.heading("pct", text="% of root", command=lambda: self._sort_by("pct"))
        self.tree.heading("action", text="Plan", command=lambda: self._sort_by("action"))
        self.tree.heading("path", text="Full path")
        self.tree.column("#0", width=300, stretch=True)
        self.tree.column("size", width=110, anchor="e", stretch=False)
        self.tree.column("files", width=80, anchor="e", stretch=False)
        self.tree.column("dirs", width=90, anchor="e", stretch=False)
        self.tree.column("pct", width=90, anchor="e", stretch=False)
        self.tree.column("action", width=130, anchor="w", stretch=False)
        self.tree.column("path", width=360, anchor="w", stretch=True)
        self.tree.configure(height=16)
        bold = ("Segoe UI", 9, "bold")
        self.tree.tag_configure("dir", font=bold)
        self.tree.tag_configure("file", foreground="#66738c")
        self.tree.tag_configure("error", foreground=ERROR_COLOR)
        self.tree.tag_configure("delete", foreground=DELETE_COLOR)
        self.tree.tag_configure("move", foreground=MOVE_COLOR)

        yscroll = ttk.Scrollbar(tree_body, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.grid(in_=tree_body, row=0, column=0, sticky="nsew")
        yscroll.grid(in_=tree_body, row=0, column=1, sticky="ns")
        xscroll.pack(side="bottom", fill="x")
        tree_body.rowconfigure(0, weight=1)
        tree_body.columnconfigure(0, weight=1)
        paned.add(tree_frame, weight=3)

        # -- bottom notebook
        notebook = ttk.Notebook(paned)
        self.notebook = notebook
        self.plan_tab = ttk.Frame(notebook, padding=10)
        self.check_tab = ttk.Frame(notebook, padding=10)
        self.groups_tab = ttk.Frame(notebook, padding=10)
        self.dash_tab = ttk.Frame(notebook, padding=10)
        self.report_tab = ttk.Frame(notebook, padding=10)
        self.imagesort_tab = ttk.Frame(notebook, padding=10)
        notebook.add(self.plan_tab, text="Plan (what-if)")
        notebook.add(self.check_tab, text="Check / dry run")
        notebook.add(self.groups_tab, text="Move groups")
        notebook.add(self.dash_tab, text="Live disk dashboard")
        notebook.add(self.report_tab, text="Report")
        notebook.add(self.imagesort_tab, text="Image sort (AI)")
        paned.add(notebook, weight=2)

        self._build_plan_tab()
        self._build_check_tab()
        self._build_groups_tab()
        self._build_dash_tab()
        self._build_report_tab()
        self._build_imagesort_tab()
        self._build_context_menu()

    def _build_plan_tab(self) -> None:
        top = ttk.Frame(self.plan_tab)
        top.pack(fill="x")
        ttk.Label(top, textvariable=self.plan_summary_var, font=("Segoe UI", 10, "bold")).pack(
            side="left"
        )
        # Big, obvious action button: this permanently deletes/moves.
        self.apply_now_btn = tk.Button(
            top,
            text="▶  APPLY NOW…",
            command=self.apply_current_plan,
            bg="#c93446",
            fg="white",
            activebackground="#9f2434",
            activeforeground="white",
            font=("Segoe UI", 12, "bold"),
            padx=22,
            pady=9,
            relief="raised",
            bd=3,
            cursor="hand2",
        )
        self.apply_now_btn.pack(side="right", padx=(10, 2))
        self.dryrun_btn = ttk.Button(top, text="Dry run check", command=self.start_preflight)
        self.dryrun_btn.pack(side="right", padx=4)
        ttk.Button(top, text="Import…", command=self.import_plan).pack(side="right", padx=4)
        ttk.Button(top, text="Clear MERGE", command=self.clear_merge_selected).pack(
            side="right", padx=4
        )
        ttk.Button(top, text="Set MERGE", command=self.set_merge_selected).pack(
            side="right", padx=4
        )
        ttk.Button(top, text="Remove selected", command=self.remove_from_plan).pack(side="right", padx=4)
        ttk.Button(top, text="Clear all", command=self.clear_plan).pack(side="right", padx=4)

        # Visible progress for the actual move/delete run (besides the status bar).
        prog = ttk.Frame(self.plan_tab)
        prog.pack(fill="x", pady=(8, 0))
        self.apply_status_var = tk.StringVar(value="Apply progress: idle")
        ttk.Label(prog, textvariable=self.apply_status_var, font=("Segoe UI", 9, "bold")).pack(
            side="left", padx=(0, 8)
        )
        self.apply_tab_var = tk.IntVar(value=0)
        self.apply_tab_bar = ttk.Progressbar(
            prog, mode="determinate", maximum=1, variable=self.apply_tab_var
        )
        self.apply_tab_bar.pack(side="left", fill="x", expand=True)

        body = ttk.Frame(self.plan_tab)
        body.pack(fill="both", expand=True, pady=(8, 0))
        cols = ("action", "name", "size", "dest", "full", "mode")
        self.plan_tree = ttk.Treeview(body, columns=cols, show="headings", selectmode="extended",
                                      height=8)
        for key, text, width in (
            ("action", "Action", 100),
            ("name", "Folder / file", 340),
            ("size", "Size", 110),
            ("dest", "Group / target", 380),
            ("full", "", 0),
            ("mode", "Mode", 80),
        ):
            self.plan_tree.heading(key, text=text)
            self.plan_tree.column(key, width=width, anchor="w" if key != "size" else "e")
        self.plan_tree.tag_configure("delete", foreground=DELETE_COLOR)
        self.plan_tree.tag_configure("move", foreground=MOVE_COLOR)
        sb = ttk.Scrollbar(body, orient="vertical", command=self.plan_tree.yview)
        self.plan_tree.configure(yscrollcommand=sb.set)
        self.plan_tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

        ttk.Label(
            self.plan_tab,
            text="Delete frees space immediately when applied. Move only frees space on the "
                 "source drive when the target is on another drive.",
            foreground="#66738c",
        ).pack(fill="x", pady=(6, 0))

    def _build_check_tab(self) -> None:
        top = ttk.Frame(self.check_tab)
        top.pack(fill="x")
        self.check_btn = ttk.Button(
            top, text="Run dry run check (Ctrl+D)", command=self.start_preflight
        )
        self.check_btn.pack(side="left", padx=(0, 8))
        self.check_progress = ttk.Progressbar(top, mode="determinate", length=220)
        self.check_progress.pack(side="left", padx=(0, 8))
        self.check_status_var = tk.StringVar(value="No check run yet.")
        ttk.Label(top, textvariable=self.check_status_var).pack(side="left")

        actions = ttk.Frame(self.check_tab)
        actions.pack(fill="x", pady=(6, 0))
        ttk.Button(actions, text="Remove problem items",
                   command=self.remove_problem_items).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="Remove missing sources",
                   command=self.remove_missing_sources).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="Enable MERGE on existing destinations",
                   command=self.enable_merge_existing).pack(side="left")
        ttk.Label(
            actions,
            text="MERGE: copy only changed files; keep destination-only files",
            foreground="#66738c",
        ).pack(side="left", padx=(8, 0))

        body = ttk.Frame(self.check_tab)
        body.pack(fill="both", expand=True, pady=(8, 0))
        self.check_text = tk.Text(body, wrap="word", state="disabled", height=12)
        self.check_text.tag_configure("ok", foreground="#0f8f5f")
        self.check_text.tag_configure("warn", foreground="#a86a00")
        self.check_text.tag_configure("bad", foreground="#c93446")
        self.check_text.tag_configure("head", font=("Segoe UI", 10, "bold"))
        self.check_text.grid(row=0, column=0, sticky="nsew")
        check_scroll = ttk.Scrollbar(body, orient="vertical", command=self.check_text.yview)
        check_scroll.grid(row=0, column=1, sticky="ns")
        self.check_text.configure(yscrollcommand=check_scroll.set)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

    def _build_groups_tab(self) -> None:
        left = ttk.LabelFrame(self.groups_tab, text="Create / update a move group", padding=10)
        left.pack(side="left", fill="y")
        ttk.Label(left, text="Group name:").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(left, textvariable=self.group_name_var, width=26).grid(row=0, column=1, pady=3)
        ttk.Label(left, text="Target folder:").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(left, textvariable=self.group_target_var, width=34).grid(row=1, column=1, pady=3)
        ttk.Button(left, text="Browse…", command=self.browse_group_target).grid(
            row=1, column=2, padx=4, pady=3
        )
        ttk.Button(left, text="Save group", command=self.save_group).grid(
            row=2, column=1, sticky="w", pady=(8, 3)
        )
        ttk.Label(left, text="A move needs a group with a target folder.",
                  foreground="#66738c").grid(row=3, column=0, columnspan=3, pady=(6, 0))

        right = ttk.LabelFrame(self.groups_tab, text="Groups", padding=10)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        self.groups_list = tk.Listbox(right, height=8, exportselection=False)
        self.groups_list.pack(side="left", fill="both", expand=True)
        gsb = ttk.Scrollbar(right, orient="vertical", command=self.groups_list.yview)
        gsb.pack(side="left", fill="y")
        self.groups_list.configure(yscrollcommand=gsb.set)
        controls = ttk.Frame(right)
        controls.pack(side="left", fill="y", padx=(8, 0))
        ttk.Button(controls, text="Use selected", command=self.use_selected_group).pack(pady=2)
        ttk.Button(controls, text="Remove group", command=self.remove_group).pack(pady=2)
        ttk.Label(controls, text="Active group:").pack(pady=(10, 0))
        ttk.Label(controls, textvariable=self.selected_group, foreground=MOVE_COLOR,
                  font=("Segoe UI", 9, "bold"), wraplength=150).pack()
        ttk.Button(controls, text="Mark selection for move", command=self.mark_move).pack(pady=(10, 2))

    def _build_dash_tab(self) -> None:
        controls = ttk.Frame(self.dash_tab)
        controls.pack(fill="x")
        ttk.Checkbutton(controls, text="Auto-refresh every", variable=self.auto_refresh,
                        command=self._schedule_disk_refresh).pack(side="left")
        ttk.Spinbox(controls, from_=1, to=3600, width=5, textvariable=self.refresh_seconds,
                    command=self._schedule_disk_refresh).pack(side="left", padx=4)
        ttk.Label(controls, text="seconds").pack(side="left")
        ttk.Button(controls, text="Refresh now", command=self._refresh_disk).pack(side="left", padx=12)

        self.disk_canvas = tk.Canvas(self.dash_tab, height=150, highlightthickness=0)
        self.disk_canvas.pack(fill="both", expand=True, pady=(10, 4))
        self.disk_canvas.bind("<Configure>", lambda _e: self._draw_dashboard())
        self.dash_text = tk.Text(self.dash_tab, height=7, wrap="word", state="disabled")
        self.dash_text.pack(fill="both", expand=True)

    def _build_report_tab(self) -> None:
        ttk.Label(
            self.report_tab,
            text="Generate a single self-contained HTML file with a drill-down folder tree, "
                 "disk summary and the current what-if plan. No internet or extra files needed.",
            wraplength=760,
        ).pack(anchor="w")
        ttk.Button(self.report_tab, text="Generate & open HTML report…",
                   command=self.export_html).pack(anchor="w", pady=12)
        self.report_path_var = tk.StringVar(value="Last report: none")
        ttk.Label(self.report_tab, textvariable=self.report_path_var, foreground="#66738c",
                  wraplength=760).pack(anchor="w")
        ttk.Button(self.report_tab, text="Open last report again",
                   command=self.open_last_report).pack(anchor="w", pady=6)

    def _build_imagesort_tab(self) -> None:
        ttk.Label(
            self.imagesort_tab,
            text="Optional local AI photo sorter (offline, deterministic, CPU only). "
                 "Step 1 classifies images without moving them; PERSON and unreadable images "
                 "always stay in the source folder. Step 2 previews moves of all other images "
                 "to <destination>/<category>/<original relative path>. Step 3 moves them. "
                 "Existing destination files are never overwritten.",
            wraplength=980,
            justify="left",
        ).pack(anchor="w")

        form = ttk.Frame(self.imagesort_tab)
        form.pack(fill="x", pady=(8, 0))
        form.columnconfigure(1, weight=1)

        ttk.Label(form, text="Source folder:").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Entry(form, textvariable=self.imagesort_source_var).grid(
            row=0, column=1, sticky="ew", padx=(8, 6), pady=2
        )
        ttk.Button(form, text="Browse…", command=self.imagesort_browse_source).grid(
            row=0, column=2, pady=2
        )

        ttk.Label(form, text="Archive destination:").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Entry(form, textvariable=self.imagesort_dest_var).grid(
            row=1, column=1, sticky="ew", padx=(8, 6), pady=2
        )
        ttk.Button(form, text="Browse…", command=self.imagesort_browse_dest).grid(
            row=1, column=2, pady=2
        )

        ttk.Label(form, text="Models folder:").grid(row=2, column=0, sticky="w", pady=2)
        ttk.Entry(form, textvariable=self.imagesort_models_var).grid(
            row=2, column=1, sticky="ew", padx=(8, 6), pady=2
        )
        ttk.Button(form, text="Browse…", command=self.imagesort_browse_models).grid(
            row=2, column=2, pady=2
        )

        ttk.Label(form, text="Manifest file:").grid(row=3, column=0, sticky="w", pady=2)
        ttk.Entry(form, textvariable=self.imagesort_manifest_var).grid(
            row=3, column=1, sticky="ew", padx=(8, 6), pady=2
        )
        ttk.Button(form, text="Browse…", command=self.imagesort_browse_manifest).grid(
            row=3, column=2, pady=2
        )

        controls = ttk.Frame(self.imagesort_tab)
        controls.pack(fill="x", pady=(8, 0))
        self.is_check_btn = ttk.Button(
            controls, text="Check setup", command=self.imagesort_check_setup
        )
        self.is_check_btn.pack(side="left", padx=(0, 6))
        self.is_classify_btn = ttk.Button(
            controls, text="1. Classify (no moves)", command=self.imagesort_classify
        )
        self.is_classify_btn.pack(side="left", padx=(0, 6))
        self.is_dryrun_btn = ttk.Button(
            controls, text="2. Dry-run archive", command=self.imagesort_dry_run
        )
        self.is_dryrun_btn.pack(side="left", padx=(0, 6))
        self.is_apply_btn = tk.Button(
            controls,
            text="3. Apply archive…",
            command=self.imagesort_apply,
            state="disabled",
            bg=MOVE_COLOR,
            fg="white",
            activebackground="#0f4e94",
            activeforeground="white",
            font=("Segoe UI", 10, "bold"),
            padx=14,
            pady=5,
            relief="raised",
            bd=2,
            cursor="hand2",
        )
        self.is_apply_btn.pack(side="left", padx=(4, 0))

        prog = ttk.Frame(self.imagesort_tab)
        prog.pack(fill="x", pady=(8, 0))
        ttk.Label(
            prog, textvariable=self.imagesort_state_var, font=("Segoe UI", 9, "bold")
        ).pack(anchor="w")
        line = ttk.Frame(prog)
        line.pack(fill="x", pady=(3, 0))
        self.is_progress_bar = ttk.Progressbar(line, mode="determinate", maximum=100)
        self.is_progress_bar.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Label(line, textvariable=self.imagesort_summary_var, foreground="#66738c").pack(
            side="left"
        )

        body = ttk.Frame(self.imagesort_tab)
        body.pack(fill="both", expand=True, pady=(8, 0))
        self.is_text = tk.Text(body, wrap="word", state="disabled", height=10)
        self.is_text.tag_configure("ok", foreground="#0f8f5f")
        self.is_text.tag_configure("warn", foreground="#a86a00")
        self.is_text.tag_configure("bad", foreground="#c93446")
        self.is_text.tag_configure("head", font=("Segoe UI", 10, "bold"))
        self.is_text.grid(row=0, column=0, sticky="nsew")
        is_scroll = ttk.Scrollbar(body, orient="vertical", command=self.is_text.yview)
        is_scroll.grid(row=0, column=1, sticky="ns")
        self.is_text.configure(yscrollcommand=is_scroll.set)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

        # Editing source/destination/manifest invalidates any previous dry run.
        for var in (
            self.imagesort_source_var,
            self.imagesort_dest_var,
            self.imagesort_manifest_var,
        ):
            var.trace_add("write", self._imagesort_fields_changed)

    def _build_context_menu(self) -> None:
        self.ctx = tk.Menu(self, tearoff=0)
        self.ctx.add_command(label="Mark for Delete", command=self.mark_delete)
        self.move_submenu = tk.Menu(self.ctx, tearoff=0)
        self.ctx.add_cascade(label="Mark for Move →", menu=self.move_submenu)
        self.ctx.add_command(label="Unmark", command=self.unmark)
        self.ctx.add_separator()
        self.ctx.add_command(label="Open in File Explorer", command=self.open_selected_path)
        self.ctx.add_command(label="Copy full path", command=self.copy_selected_path)
        self.ctx.add_separator()
        self.ctx.add_command(label="Expand branch", command=self.expand_branch)
        self.ctx.add_command(label="Collapse branch", command=self.collapse_branch)
        self._refresh_move_submenu()

    # --------------------------------------------------------------- events
    def _wire_events(self) -> None:
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<<TreeviewOpen>>", self._on_tree_open)
        self.tree.bind("<Button-3>", self._on_right_click)
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<Delete>", lambda _e: self.unmark())
        self.groups_list.bind("<<ListboxSelect>>", lambda _e: self.use_selected_group())
        self.notebook.bind("<<NotebookTabChanged>>", self._imagesort_tab_changed)
        self.bind("<F5>", lambda _e: self.start_scan())
        self.bind("<Control-h>", lambda _e: self.export_html())
        self.bind("<Control-s>", lambda _e: self.export_plan_json())
        self.bind("<Control-d>", lambda _e: self.start_preflight())
        self.bind("<Destroy>", self._on_destroy)

    def _on_destroy(self, event) -> None:
        if event.widget is not self:
            return
        for attribute in ("_after_poll", "_after_disk"):
            after_id = getattr(self, attribute, None)
            if after_id:
                try:
                    self.after_cancel(after_id)
                except (ValueError, tk.TclError):
                    pass
                setattr(self, attribute, None)

    def _schedule_poll(self) -> None:
        if self._after_poll:
            self.after_cancel(self._after_poll)
        self._after_poll = self.after(120, self._poll_queue)

    def _poll_queue(self) -> None:
        try:
            while True:
                message = self.q.get_nowait()
                kind = message[0]
                if kind == "progress":
                    _, path, dirs, files, _bytes = message
                    self._set_status(
                        f"Scanning… {dirs:,} folders · {files:,} files — {short_path(path, 80)}"
                    )
                elif kind == "done":
                    self._on_scan_done(message[1])
                elif kind == "cancelled":
                    self._finish_scan("Scan cancelled.")
                elif kind == "error":
                    self._finish_scan("")
                    messagebox.showerror("Scan failed", message[1])
                elif kind == "pre_progress":
                    _, path, checked = message
                    self.check_status_var.set(
                        f"Checking… {checked:,} items — {short_path(path, 62)}"
                    )
                elif kind == "pre_done":
                    self._finish_preflight(message[1])
                elif kind == "pre_error":
                    self._finish_preflight(None)
                    messagebox.showerror("Dry run failed", message[1])
                elif kind == "apply_log":
                    self._append_check(message[1] + "\n")
                    self._set_status(message[1][:130])
                elif kind == "apply_progress":
                    _, done, total, path = message
                    maximum = max(total, 1)
                    self.apply_bar.configure(maximum=maximum)
                    self.apply_tab_bar.configure(maximum=maximum)
                    self.apply_var.set(done)
                    self.apply_tab_var.set(done)
                    self.apply_status_var.set(
                        f"Applying {done}/{total} — {short_path(path, 80)}"
                    )
                    self._set_status(f"Applying {done}/{total}: {short_path(path, 74)}")
                elif kind == "apply_done":
                    self._finish_apply(message[1], message[2])
                elif kind == "apply_error":
                    self._finish_apply(None)
                    messagebox.showerror("Apply failed", message[1])
                elif kind == "is_progress":
                    _, name, done, total = message
                    maximum = max(int(total), 1)
                    value = min(int(done), maximum)
                    self.is_progress_bar.configure(maximum=maximum, value=value)
                    self.imagesort_state_var.set(f"{name}: {done:,}/{total:,}")
                    self._set_status(f"Image sort — {name} {done:,}/{total:,}")
                elif kind == "is_done":
                    self._finish_imagesort(message[1], message[2])
                elif kind == "is_error":
                    self._finish_imagesort_error(message[1], message[2])
        except queue.Empty:
            pass
        self._after_poll = self.after(120, self._poll_queue)

    def _schedule_disk_refresh(self) -> None:
        if self._after_disk:
            self.after_cancel(self._after_disk)
            self._after_disk = None
        if self.auto_refresh.get():
            try:
                seconds = max(1, int(self.refresh_seconds.get()))
            except (ValueError, tk.TclError):
                seconds = 5
            self._after_disk = self.after(seconds * 1000, self._refresh_disk)

    def _refresh_disk(self) -> None:
        probe = self.root_var.get().strip() or os.path.abspath(os.sep)
        try:
            self.disk = DiskUsage.for_path(probe)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Disk info unavailable: {exc}")
        self._update_dashboard()
        self._schedule_disk_refresh()

    # ------------------------------------------------------- dry run / check
    def _append_check(self, text: str, tag: Optional[str] = None) -> None:
        self.check_text.configure(state="normal")
        if tag:
            self.check_text.insert("end", text, tag)
        else:
            self.check_text.insert("end", text)
        self.check_text.see("end")
        self.check_text.configure(state="disabled")

    def start_preflight(self) -> None:
        """Read-only check: paths exist, targets writable, locks and diffs."""
        if self.preflight_running or self.applying:
            return
        if not self.plan.items:
            messagebox.showinfo("Empty plan", "Mark or import items first.")
            return
        self.preflight_running = True
        self.check_btn.configure(state="disabled")
        self.dryrun_btn.configure(state="disabled")
        self.check_text.configure(state="normal")
        self.check_text.delete("1.0", "end")
        self.check_text.configure(state="disabled")
        self.check_progress.configure(mode="indeterminate", value=0)
        self.check_progress.start(12)
        self.check_status_var.set("Starting dry run check…")
        self._set_status("Dry run: checking paths, locks and differences…")

        def worker() -> None:
            try:
                result = preflight_plan(
                    self.plan,
                    progress=lambda path, checked: self.q.put(("pre_progress", path, checked)),
                )
                self.q.put(("pre_done", result))
            except Exception as exc:  # noqa: BLE001
                self.q.put(("pre_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_preflight(self, result: Optional[PreflightResult]) -> None:
        self.preflight_running = False
        self.check_btn.configure(state="normal")
        self.dryrun_btn.configure(state="normal")
        self.check_progress.stop()
        self.check_progress.configure(mode="determinate", value=100 if result is not None else 0)
        if result is not None:
            self.last_preflight = result
            self._show_preflight(result)

    def _show_preflight(self, result: PreflightResult) -> None:
        self.check_text.configure(state="normal")
        self.check_text.delete("1.0", "end")
        verdict_tag = "ok" if result.ok else "bad"
        self._append_check(
            f"Dry run check — {len(result.items)} item(s), "
            f"{result.checked_files:,} file/folder(s) probed\n",
            "head",
        )
        self._append_check(
            f"VERDICT: {'READY' if result.ok else 'NOT READY'} — "
            f"{len(result.problems)} problem(s), {len(result.warnings)} note(s)\n\n",
            verdict_tag,
        )
        for number, item in enumerate(result.items, start=1):
            self._append_check(
                f"{number}. {item.action.upper()}  {item.path}\n",
                "ok" if item.ok else "bad",
            )
            self._append_check(
                f"   Source: {'EXISTS' if item.exists else 'MISSING'} · "
                f"{human_size(item.size)} · {item.source_files:,} file(s)\n",
                "ok" if item.exists else "bad",
            )
            if item.action == "move":
                self._append_check(
                    f"   Target: {item.target or '(none)'} — "
                    f"{'writable/creatable' if item.target_ready else 'NOT WRITABLE'}\n",
                    "ok" if item.target_ready else "bad",
                )
                self._append_check(
                    f"   Destination: {item.destination or '(none)'} — "
                    f"{'already exists' if item.dest_exists else 'new'}\n",
                    "warn" if item.dest_exists else None,
                )
                self._append_check(
                    f"   Drive: {'same (no space freed)' if item.same_drive else 'different'}\n",
                    "warn" if item.same_drive else None,
                )
                if item.merge_mode:
                    self._append_check(
                        "   MODE: MERGE — allowed even with an existing destination\n",
                        "ok",
                    )
                if item.diff is not None:
                    diff = item.diff
                    self._append_check(
                        f"   Compare: {diff['source_files']:,} source file(s); "
                        f"missing {diff['missing_count']:,}, "
                        f"size-diff {diff['mismatch_count']:,}, "
                        f"only-at-destination {diff['extra_count']:,}\n",
                        "warn" if (diff["missing_count"] or diff["mismatch_count"]) else "ok",
                    )
                    for rel in diff["missing"][:5]:
                        self._append_check(f"      MISSING  {rel}\n", "warn")
                    for rel in diff["mismatch"][:5]:
                        self._append_check(f"      DIFFER   {rel}\n", "warn")
                if item.locked_count:
                    self._append_check(f"   Locked / in use: {item.locked_count:,}\n", "bad")
                    for sample in item.locked_samples[:5]:
                        self._append_check(f"      LOCKED  {sample}\n", "bad")
                if item.readonly_count:
                    self._append_check(
                        f"   Read-only: {item.readonly_count:,} (auto-handled)\n", "warn"
                    )
                if item.system_count:
                    self._append_check(
                        f"   System/protected: {item.system_count:,}\n", "warn"
                    )
                    for sample in item.system_samples[:5]:
                        self._append_check(f"      SYSTEM  {sample}\n", "warn")
            for problem in item.problems:
                self._append_check(f"   PROBLEM: {problem}\n", "bad")
            for warning in item.warnings[:8]:
                self._append_check(f"   note: {warning}\n", "warn")
            if len(item.warnings) > 8:
                self._append_check(f"   … and {len(item.warnings) - 8} more note(s)\n", "warn")
            self._append_check("\n")

        self.check_text.configure(state="disabled")
        self.check_status_var.set(
            f"{'READY' if result.ok else 'NOT READY'} — {len(result.problems)} problem(s)"
        )
        self._set_status(
            f"Dry run finished: {len(result.items)} item(s), "
            f"{len(result.problems)} problem(s)."
        )
        if self.notebook:
            self.notebook.select(self.check_tab)
        if result.ok:
            messagebox.showinfo("Dry run: READY", "All items passed the preflight check.")
        else:
            messagebox.showwarning(
                "Dry run: NOT READY",
                f"{len(result.problems)} problem(s) found. See the Check / dry run tab.",
                icon="warning",
            )

    # ------------------------------------------------- plan cleanup / merge
    def _selected_plan_paths(self) -> List[str]:
        paths: List[str] = []
        for iid in self.plan_tree.selection():
            values = self.plan_tree.item(iid, "values")
            if values and len(values) >= 5:
                paths.append(str(values[4]))
        return paths

    def set_merge_selected(self) -> None:
        paths = self._selected_plan_paths()
        if not paths:
            messagebox.showinfo("No selection", "Select move items in the Plan tab first.")
            return
        count = 0
        for path in paths:
            item = self.plan.get(path)
            if item and item.action == "move":
                item.force_merge = True
                count += 1
        self._after_plan_change()
        self._set_status(f"MERGE enabled for {count:,} move item(s).")

    def clear_merge_selected(self) -> None:
        paths = self._selected_plan_paths()
        if not paths:
            messagebox.showinfo("No selection", "Select items in the Plan tab first.")
            return
        count = 0
        for path in paths:
            item = self.plan.get(path)
            if item and item.action == "move":
                item.force_merge = False
                count += 1
        self._after_plan_change()
        self._set_status(f"MERGE cleared for {count:,} move item(s).")

    def _remove_paths_from_plan(self, paths: List[str], title: str) -> None:
        if not paths:
            messagebox.showinfo("Nothing to remove", "No matching items found.")
            return
        if not messagebox.askyesno(
            title, f"Remove {len(paths):,} item(s) from the plan?"
        ):
            return
        for path in paths:
            self.plan.remove(path)
        self._after_plan_change()
        self._set_status(f"Removed {len(paths):,} item(s) from the plan.")

    def remove_problem_items(self) -> None:
        result = self.last_preflight
        if result is None:
            messagebox.showinfo("No check yet", "Run a dry run check first.")
            return
        self._remove_paths_from_plan(
            [item.path for item in result.items if item.problems],
            "Remove problem items",
        )

    def remove_missing_sources(self) -> None:
        result = self.last_preflight
        if result is None:
            messagebox.showinfo("No check yet", "Run a dry run check first.")
            return
        self._remove_paths_from_plan(
            [item.path for item in result.items if not item.exists],
            "Remove missing sources",
        )

    def enable_merge_existing(self) -> None:
        count = 0
        for item in self.plan.items.values():
            if item.action != "move" or not item.target:
                continue
            destination = os.path.join(
                item.target, os.path.basename(item.path.rstrip(os.sep))
            )
            if os.path.exists(destination) and not item.force_merge:
                item.force_merge = True
                count += 1
        if not count:
            messagebox.showinfo(
                "No existing destinations",
                "No move items have an existing destination folder needing MERGE.",
            )
            return
        self._after_plan_change()
        self._set_status(
            f"MERGE enabled for {count:,} item(s); run the dry run check again to review."
        )

    # ------------------------------------------------------ apply in thread
    def _apply_manifest(
        self, manifest: str, expected_count: int, clear_on_success: bool = True
    ) -> None:
        self.applying = True
        for button in (self.scan_btn, self.apply_now_btn, self.dryrun_btn, self.check_btn):
            button.configure(state="disabled")
        self.apply_var.set(0)
        self.apply_bar.configure(maximum=max(expected_count, 1))
        self.apply_tab_var.set(0)
        self.apply_tab_bar.configure(maximum=max(expected_count, 1))
        self.apply_status_var.set(f"Applying 0/{expected_count} — starting…")
        self._set_status(f"Applying 0/{expected_count}…")
        self._append_check(f"\n=== APPLYING {manifest} ===\n", "head")

        def worker() -> None:
            try:
                result = execute_plan(
                    manifest,
                    execute=True,
                    log=lambda message: self.q.put(("apply_log", message)),
                    progress=lambda done, total, path: self.q.put(
                        ("apply_progress", done, total, path)
                    ),
                )
                self.q.put(("apply_done", result, clear_on_success))
            except Exception as exc:  # noqa: BLE001
                self.q.put(("apply_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_apply(self, result: Optional[dict], clear_on_success: bool = True) -> None:
        self.applying = False
        for button in (self.scan_btn, self.apply_now_btn, self.dryrun_btn, self.check_btn):
            button.configure(state="normal")
        if result is None:
            self.apply_status_var.set("Apply failed — see the Check / dry run tab.")
            return
        processed = result["deleted"] + result["moved"] + result["failed"]
        self.apply_var.set(processed)
        self.apply_tab_var.set(processed)
        self.apply_status_var.set(
            f"Done: deleted {result['deleted']} · moved {result['moved']} "
            f"· failed {result['failed']}"
        )
        messagebox.showinfo(
            "Plan applied",
            f"deleted={result['deleted']}  moved={result['moved']}  "
            f"failed={result['failed']}\n\nDetails were written to the Check / dry run tab.",
        )
        if result["failed"] == 0:
            if clear_on_success:
                self.plan.clear()
                self._after_plan_change()
            self._refresh_disk()
            self._set_status("Plan applied successfully. Disk info refreshed.")

    # ------------------------------------------------------------- scanning
    def browse_root(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.root_var.get() or None, title="Select root folder")
        if chosen:
            self.root_var.set(os.path.abspath(chosen))
            if not self.imagesort_source_var.get().strip():
                self.imagesort_source_var.set(os.path.abspath(chosen))
            self._set_status(f"Root set to {chosen} — press Scan.")
            self._refresh_disk()

    def start_scan(self) -> None:
        if self.scanning:
            return
        root_path = self.root_var.get().strip()
        if not root_path:
            messagebox.showwarning("No root", "Choose a root folder first.")
            return
        root_path = os.path.abspath(os.path.expanduser(root_path))
        if not os.path.isdir(root_path):
            messagebox.showerror("Invalid root", f"Not a folder:\n{root_path}")
            return
        self.root_var.set(root_path)
        self.scanning = True
        self.cancel_event.clear()
        self.scan_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.progress.start(14)
        self._set_status("Starting scan…")

        def worker() -> None:
            try:
                result = scan_tree(
                    root_path,
                    progress=lambda p, d, f, b: self.q.put(("progress", p, d, f, b)),
                    should_cancel=self.cancel_event.is_set,
                )
                self.q.put(("done", result))
            except ScanCancelled:
                self.q.put(("cancelled",))
            except Exception as exc:  # noqa: BLE001
                self.q.put(("error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def cancel_scan(self) -> None:
        if self.scanning:
            self.cancel_event.set()
            self._set_status("Cancelling…")

    def _finish_scan(self, status: str) -> None:
        self.scanning = False
        self.progress.stop()
        self.scan_btn.configure(state="normal")
        self.cancel_btn.configure(state="disabled")
        self._set_status(status)

    def _on_scan_done(self, result: ScanResult) -> None:
        self._finish_scan("")
        if self.plan.items:
            self.plan.clear()
            self._set_status("Note: previous plan was cleared for the new scan. ")
        self.scan_result = result
        self.plan.scan_root = result.root
        self.node_by_path = result.index()
        self._populate_tree()
        self._refresh_plan_ui()
        self._refresh_disk()
        stats = result.stats
        self._set_status(
            f"Scanned {stats.root}: {human_size(stats.total_size)} in "
            f"{stats.file_count:,} files / {stats.dir_count:,} folders "
            f"({stats.elapsed_seconds:.2f}s)"
            + (f" · {len(stats.errors):,} unreadable items" if stats.errors else "")
        )

    # ----------------------------------------------------------------- tree
    def _sort_value(self, node: Node):
        if self.sort_key == "name":
            return node.name.lower()
        if self.sort_key == "files":
            return node.file_count
        if self.sort_key == "dirs":
            return node.dir_count
        if self.sort_key == "pct":
            return node.size
        if self.sort_key == "action":
            item = self.plan.get(node.path)
            return (item.action if item else "") + node.name.lower()
        return node.size

    def _sort_by(self, key: str) -> None:
        if self.sort_key == key:
            self.sort_desc = not self.sort_desc
        else:
            self.sort_key = key
            self.sort_desc = key not in ("name", "action")
        self._populate_tree()

    def _values(self, node: Node) -> tuple:
        total = self.scan_result.total_size if self.scan_result else 0
        item = self.plan.get(node.path)
        if item is None:
            action = ""
        elif item.action == "delete":
            action = "DELETE"
        else:
            action = f"MOVE → {item.group or short_path(item.target or '', 28)}"
        return (
            human_size(node.size),
            f"{node.file_count:,}",
            f"{node.dir_count:,}",
            f"{percent(node.size, total):.2f}",
            action,
            short_path(node.path, 110),
        )

    def _tags(self, node: Node) -> tuple:
        tags: list[str] = ["dir" if node.is_dir else "file"]
        if node.error:
            tags.append("error")
        item = self.plan.get(node.path)
        if item:
            tags.append("delete" if item.action == "delete" else "move")
        return tuple(tags)

    def _add_children(self, parent_iid: str, node: Node) -> None:
        children = sorted(node.children, key=self._sort_value, reverse=self.sort_desc)
        for child in children:
            iid = self.tree.insert(
                parent_iid, "end", text=child.name, values=self._values(child),
                tags=self._tags(child), open=False,
            )
            self.iid_to_node[iid] = child
            norm = os.path.normcase(os.path.abspath(child.path))
            self.node_to_iid[norm] = iid
        self.populated.add(parent_iid)

    def _populate_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self.iid_to_node.clear()
        self.node_to_iid.clear()
        self.populated.clear()
        if not self.scan_result:
            return
        root = self.scan_result.root_node
        iid = self.tree.insert(
            "", "end", text=root.name, values=self._values(root),
            tags=self._tags(root), open=True,
        )
        self.iid_to_node[iid] = root
        self.node_to_iid[os.path.normcase(os.path.abspath(root.path))] = iid
        self._add_children(iid, root)

    def _on_tree_open(self, _event=None) -> None:
        iid = self.tree.focus()
        node = self.iid_to_node.get(iid)
        if node and node.children and iid not in self.populated:
            self._add_children(iid, node)

    def _refresh_row(self, iid: str) -> None:
        node = self.iid_to_node.get(iid)
        if node and self.tree.exists(iid):
            self.tree.item(iid, values=self._values(node), tags=self._tags(node))

    def _on_select(self, _event=None) -> None:
        nodes = self._selected_nodes(dedupe=True)
        if not nodes:
            self.selection_var.set("Selection: none")
            return
        total = sum(n.size for n in nodes)
        self.selection_var.set(
            f"Selection: {len(nodes):,} item(s) · {human_size(total)}"
        )

    def _selected_nodes(self, dedupe: bool = True) -> List[Node]:
        nodes = [self.iid_to_node[i] for i in self.tree.selection() if i in self.iid_to_node]
        if not dedupe:
            return nodes
        nodes.sort(key=lambda n: len(n.path))
        result: List[Node] = []
        for node in nodes:
            prefix = node.path.rstrip(os.sep) + os.sep
            if any(prefix.startswith(other.path.rstrip(os.sep) + os.sep)
                   for other in result):
                continue
            result.append(node)
        return result

    def _on_right_click(self, event) -> None:
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        if iid not in self.tree.selection():
            self.tree.selection_set(iid)
            self.tree.focus(iid)
        self.move_submenu.delete(0, "end")
        groups = sorted(self.plan.groups)
        if not groups:
            self.move_submenu.add_command(
                label="(create a group in the 'Move groups' tab first)",
                state="disabled",
            )
        else:
            for name in groups:
                self.move_submenu.add_command(
                    label=f"{name} → {short_path(self.plan.groups[name].target, 42)}",
                    command=lambda n=name: self.mark_move(group_name=n),
                )
        try:
            self.ctx.tk_popup(event.x_root, event.y_root)
        finally:
            self.ctx.grab_release()

    def _on_double_click(self, event) -> None:
        iid = self.tree.identify_row(event.y)
        if iid and iid in self.tree.selection():
            self.open_selected_path()

    def expand_branch(self) -> None:
        selected = self.tree.selection()
        if not selected:
            return
        def walk(iid: str) -> None:
            node = self.iid_to_node.get(iid)
            if node and node.children and iid not in self.populated:
                self._add_children(iid, node)
            self.tree.item(iid, open=True)
            for child in self.tree.get_children(iid):
                walk(child)
        for iid in selected:
            walk(iid)

    def collapse_branch(self) -> None:
        def walk(iid: str) -> None:
            self.tree.item(iid, open=False)
            for child in self.tree.get_children(iid):
                walk(child)
        for iid in self.tree.selection():
            walk(iid)

    def expand_all(self) -> None:
        def walk(iid: str) -> None:
            node = self.iid_to_node.get(iid)
            if node and node.children and iid not in self.populated:
                self._add_children(iid, node)
            self.tree.item(iid, open=True)
            for child in self.tree.get_children(iid):
                walk(child)
        for iid in self.tree.get_children(""):
            walk(iid)

    def collapse_all(self) -> None:
        for iid in self.tree.get_children(""):
            self.tree.item(iid, open=False)

    def open_selected_path(self) -> None:
        nodes = self._selected_nodes(dedupe=True)
        if not nodes:
            return
        path = nodes[0].path
        try:
            if os.name == "nt":
                os.startfile(path)  # noqa: S606 - opens in Explorer
            else:
                import subprocess
                subprocess.Popen(["xdg-open", path])
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Cannot open", str(exc))

    def copy_selected_path(self) -> None:
        nodes = self._selected_nodes(dedupe=True)
        if not nodes:
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(n.path for n in nodes))
        self._set_status(f"Copied {len(nodes):,} path(s) to clipboard.")

    # ----------------------------------------------------------------- plan
    def _after_plan_change(self) -> None:
        self._refresh_plan_ui()
        self._refresh_dashboard_text()
        self._update_dashboard()

    def _refresh_move_submenu(self) -> None:
        if not hasattr(self, "move_submenu"):
            return
        self.move_submenu.delete(0, "end")
        if not self.plan.groups:
            self.move_submenu.add_command(label="(no groups yet)", state="disabled")
        else:
            for name in sorted(self.plan.groups):
                self.move_submenu.add_command(
                    label=f"{name} → {short_path(self.plan.groups[name].target, 42)}",
                    command=lambda n=name: self.mark_move(group_name=n),
                )

    def mark_delete(self) -> None:
        nodes = self._selected_nodes(dedupe=True)
        if not nodes:
            return
        for node in nodes:
            self.plan.add_delete(node.path, node.size, node.kind)
        self._after_plan_change()
        self._set_status(f"Marked {len(nodes):,} item(s) for simulated DELETE.")

    def mark_move(self, group_name: Optional[str] = None) -> None:
        nodes = self._selected_nodes(dedupe=True)
        if not nodes:
            return
        name = group_name or self.selected_group.get().strip()
        try:
            for node in nodes:
                self.plan.add_move(node.path, name, node.size, node.kind)
        except PlanError as exc:
            messagebox.showwarning("Move needs a destination", str(exc))
            return
        self._after_plan_change()
        self._set_status(f"Marked {len(nodes):,} item(s) for simulated MOVE → {name}.")

    def unmark(self) -> None:
        nodes = self._selected_nodes(dedupe=False)
        if not nodes:
            return
        for node in nodes:
            self.plan.remove(node.path)
        self._after_plan_change()

    def remove_from_plan(self) -> None:
        iids = self.plan_tree.selection()
        if not iids:
            return
        for iid in iids:
            values = self.plan_tree.item(iid, "values")
            if values and len(values) >= 5:
                self.plan.remove(values[4])
        self._after_plan_change()

    def clear_plan(self) -> None:
        if self.plan.items and messagebox.askyesno(
            "Clear plan", "Remove all marked items from the plan?"
        ):
            self.plan.clear()
            self._after_plan_change()

    def _refresh_plan_ui(self) -> None:
        for iid in list(self.plan_tree.get_children()):
            self.plan_tree.delete(iid)
        for item in sorted(self.plan.items.values(), key=lambda i: (-i.size, i.path.lower())):
            dest = (
                "—" if item.action == "delete"
                else f"{item.group or 'target'} → {short_path(item.target or '', 48)}"
            )
            self.plan_tree.insert(
                "", "end",
                values=(
                    item.action.upper(), short_path(item.path, 90), human_size(item.size),
                    dest, item.path,
                    "MERGE" if item.force_merge else "normal",
                ),
                tags=(item.action,),
            )
        sim = self.plan.simulate()
        self.plan_summary_var.set(
            f"Plan: {len(self.plan.items):,} items · {human_size(self.plan.total_size)} "
            f"({sim.delete_count:,} delete / {sim.move_count:,} move)"
        )
        for iid in self.iid_to_node:
            self._refresh_row(iid)
        self._refresh_groups_ui()

    # --------------------------------------------------------------- groups
    def browse_group_target(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.group_target_var.get() or None,
                                         title="Select move target folder")
        if chosen:
            self.group_target_var.set(os.path.abspath(chosen))

    def save_group(self) -> None:
        try:
            self.plan.add_group(self.group_name_var.get(), self.group_target_var.get())
        except PlanError as exc:
            messagebox.showwarning("Invalid group", str(exc))
            return
        self.selected_group.set(self.group_name_var.get().strip())
        self._refresh_groups_ui()
        self._after_plan_change()
        self._set_status(f"Group saved: {self.selected_group.get()}")

    def remove_group(self) -> None:
        selection = self.groups_list.curselection()
        if not selection:
            return
        name = self.groups_list.get(selection[0]).split(" → ")[0]
        if self.plan.remove_group(name):
            if self.selected_group.get() == name:
                self.selected_group.set("")
            self._refresh_groups_ui()
            self._after_plan_change()

    def use_selected_group(self) -> None:
        selection = self.groups_list.curselection()
        if not selection:
            return
        name = self.groups_list.get(selection[0]).split(" → ")[0]
        self.selected_group.set(name)
        group = self.plan.groups.get(name)
        if group:
            self.group_name_var.set(group.name)
            self.group_target_var.set(group.target)

    def _refresh_groups_ui(self) -> None:
        if not hasattr(self, "groups_list"):
            return
        self.groups_list.delete(0, "end")
        for name in sorted(self.plan.groups):
            group = self.plan.groups[name]
            self.groups_list.insert("end", f"{name} → {short_path(group.target, 60)}")
        self._refresh_move_submenu()

    # ------------------------------------------------------------ dashboard
    def _update_dashboard(self) -> None:
        self._draw_dashboard()
        self._refresh_dashboard_text()

    def _draw_dashboard(self) -> None:
        canvas = self.disk_canvas
        canvas.delete("all")
        if not self.disk:
            canvas.create_text(20, 30, anchor="w", text="No disk information yet.", fill="#66738c")
            return
        width = max(canvas.winfo_width(), 500)
        pad = 18
        bar_h = 30
        inner = width - 2 * pad
        total = max(self.disk.total, 1)
        disk = self.disk
        projected = self.plan.projected_free(disk) if self.plan.items else disk.free

        y = 14
        canvas.create_text(pad, y, anchor="w", text=f"Volume: {disk.path}",
                           font=("Segoe UI", 10, "bold"))
        y += 24
        used_w = inner * (disk.used / total)
        canvas.create_rectangle(pad, y, pad + used_w, y + bar_h, fill="#ffc46b", outline="")
        canvas.create_rectangle(pad + used_w, y, width - pad, y + bar_h, fill="#48d597", outline="")
        canvas.create_text(pad + 8, y + bar_h / 2, anchor="w",
                           text=f"Used {human_size(disk.used)} ({disk.used_pct:.1f}%)",
                           fill="#2a2010")
        canvas.create_text(width - pad - 8, y + bar_h / 2, anchor="e",
                           text=f"Free {human_size(disk.free)} ({disk.free_pct:.1f}%)",
                           fill="#0d2b20")
        y += bar_h + 14

        proj_used = total - min(total, projected)
        proj_used_w = inner * (proj_used / total)
        canvas.create_rectangle(pad, y, pad + proj_used_w, y + bar_h, fill="#ffc46b", outline="")
        canvas.create_rectangle(pad + proj_used_w, y, width - pad, y + bar_h,
                                fill="#57b6ff", outline="")
        canvas.create_text(pad + 8, y + bar_h / 2, anchor="w",
                           text=f"After plan: used {human_size(proj_used)}", fill="#2a2010")
        canvas.create_text(width - pad - 8, y + bar_h / 2, anchor="e",
                           text=f"Projected free {human_size(projected)}", fill="#0b2540")

    def _refresh_dashboard_text(self) -> None:
        if not hasattr(self, "dash_text"):
            return
        sim = self.plan.simulate()
        drive = drive_of(self.disk.path) if self.disk else drive_of(self.root_var.get() or os.sep)
        net = sim.net_for_drive(drive.upper() if os.name == "nt" else drive)
        lines = [
            f"Live volume: {self.disk.path if self.disk else 'unknown'}",
            f"Marked for delete: {sim.delete_count:,} item(s) · {human_size(sim.delete_bytes)}",
            f"Marked for move:   {sim.move_count:,} item(s) · {human_size(sim.move_bytes)}",
            f"Net space change on this drive: {human_size(net)}",
            f"Current free:      {human_size(self.disk.free) if self.disk else '?'}",
            f"Projected free:    {human_size(self.plan.projected_free(self.disk)) if self.disk else '?'}",
        ]
        if sim.freed_on_drive or sim.added_on_drive:
            lines.append("Per-volume effects:")
            for vol in sorted(set(sim.freed_on_drive) | set(sim.added_on_drive)):
                lines.append(
                    f"  {vol}  freed {human_size(sim.freed_on_drive.get(vol, 0))} · "
                    f"used {human_size(sim.added_on_drive.get(vol, 0))}"
                )
        if sim.warnings:
            lines.append(f"Notes: {len(sim.warnings)} (see HTML report).")
        self.dash_text.configure(state="normal")
        self.dash_text.delete("1.0", "end")
        self.dash_text.insert("1.0", "\n".join(lines))
        self.dash_text.configure(state="disabled")

    # --------------------------------------------------------------- export
    def _need_scan(self) -> bool:
        if not self.scan_result:
            messagebox.showwarning("Nothing to export", "Scan a folder first.")
            return False
        return True

    def export_html(self) -> None:
        if not self._need_scan():
            return
        path = filedialog.asksaveasfilename(
            title="Save HTML report",
            defaultextension=".html",
            filetypes=[("HTML report", "*.html"), ("All files", "*.*")],
            initialfile=f"zfoldersize-{timestamp_slug()}.html",
        )
        if not path:
            return
        try:
            write_html(path, self.scan_result, plan=self.plan, disk=self.disk,
                       title=f"zfoldersize — {self.scan_result.root}")
            self.last_html = path
            self.report_path_var.set(f"Last report: {path}")
            self._set_status(f"HTML report written: {path}")
            if messagebox.askyesno("Report ready", "Open the HTML report in your browser now?"):
                self.open_last_report()
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Export failed", str(exc))

    def open_last_report(self) -> None:
        if not self.last_html or not os.path.exists(self.last_html):
            messagebox.showinfo("No report", "Generate an HTML report first.")
            return
        webbrowser.open(pathlib.Path(self.last_html).as_uri())

    def export_plan_json(self) -> None:
        self._save_plan("json")

    def export_plan_csv(self) -> None:
        self._save_plan("csv")

    def export_plan_ps(self) -> None:
        self._save_plan("ps1")

    def _save_plan(self, fmt: str) -> None:
        ext = {"json": ".json", "csv": ".csv", "ps1": ".ps1"}[fmt]
        labels = {
            "json": ("JSON manifest", "*.json"),
            "csv": ("CSV list", "*.csv"),
            "ps1": ("PowerShell script", "*.ps1"),
        }
        path = filedialog.asksaveasfilename(
            title=f"Save plan ({fmt.upper()})",
            defaultextension=ext,
            filetypes=[labels[fmt], ("All files", "*.*")],
            initialfile=f"zfoldersize-plan-{timestamp_slug()}{ext}",
        )
        if not path:
            return
        try:
            stats = self.scan_result.stats.__dict__ if self.scan_result else None
            if fmt == "json":
                self.plan.save_json(path, self.disk, stats)
            elif fmt == "csv":
                self.plan.save_csv(path)
            else:
                self.plan.save_powershell(path)
            self._set_status(f"Plan exported: {path}")
            if fmt == "ps1":
                messagebox.showinfo(
                    "PowerShell plan",
                    "The script is a DRY RUN by default.\n"
                    "Run it with -Execute only after reviewing the list.",
                )
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Export failed", str(exc))

    def import_plan(self) -> None:
        initial_dir = "E:\\" if os.path.isdir("E:\\") else None
        path = filedialog.askopenfilename(
            title="Import a saved plan (JSON or CSV)",
            filetypes=[
                ("Plan files", "*.json *.csv"),
                ("JSON manifest", "*.json"),
                ("CSV list", "*.csv"),
                ("All files", "*.*"),
            ],
            initialdir=initial_dir,
        )
        if not path:
            return
        try:
            imported = load_plan(path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Import failed", str(exc))
            return
        if not imported.items:
            messagebox.showwarning("Empty file", "No delete/move rows found in this file.")
            return
        self.plan = imported
        self._refresh_groups_ui()
        self._after_plan_change()
        source = "CSV" if path.lower().endswith(".csv") else "JSON"
        self._set_status(
            f"Imported {source} plan: {path} "
            f"({len(self.plan.items):,} items, {len(self.plan.groups):,} groups) "
            "— checking paths now…"
        )
        self.start_preflight()

    def apply_current_plan(self) -> None:
        """Permanently apply the plan currently marked in the GUI."""
        if not self.plan.items:
            messagebox.showinfo("Empty plan", "Mark a folder for delete/move first.")
            return
        # A missing target folder is fine: execute_plan creates it.
        problems = [
            p for p in self.plan.validate()
            if not p.startswith("Target folder does not exist")
        ]
        if problems:
            messagebox.showerror(
                "Plan has problems",
                "Fix these before applying:\n\n" + "\n".join(problems[:12]),
            )
            return

        lines = []
        for item in sorted(self.plan.items.values(), key=lambda i: -i.size)[:15]:
            destination = "—" if item.action == "delete" else (item.target or "?")
            lines.append(
                f"{item.action.upper():6} {short_path(item.path, 58)} → "
                f"{short_path(destination, 42)}"
            )
        extra = "" if len(self.plan.items) <= 15 else f"\n… and {len(self.plan.items) - 15:,} more"
        warning = (
            "This will PERMANENTLY delete and/or move the folders below.\n"
            "There is NO undo and no recycle bin.\n\n"
            + "\n".join(lines) + extra + "\n\n"
            "Continue?"
        )
        if not messagebox.askokcancel("REAL action — DANGER", warning, icon="warning"):
            return
        if not messagebox.askyesno(
            "Final confirmation",
            "Are you absolutely sure? The changes happen immediately.",
            icon="warning",
        ):
            return

        stats = self.scan_result.stats.__dict__ if self.scan_result else None
        manifest = os.path.join(
            tempfile.gettempdir(), f"zfoldersize-apply-{timestamp_slug()}.json"
        )
        try:
            self.plan.save_json(manifest, self.disk, stats)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Cannot save temporary manifest", str(exc))
            return
        self._apply_manifest(manifest, len(self.plan.items))

    def apply_plan_dialog(self) -> None:
        path = filedialog.askopenfilename(
            title="Select a saved plan to apply (JSON or CSV)",
            filetypes=[
                ("Plan files", "*.json *.csv"),
                ("JSON manifest", "*.json"),
                ("CSV list", "*.csv"),
                ("All files", "*.*"),
            ],
            initialdir="E:\\" if os.path.isdir("E:\\") else None,
        )
        if not path:
            return
        try:
            plan = load_plan(path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Invalid plan file", str(exc))
            return
        preview = "\n".join(
            f"{i.action.upper():6} {short_path(i.path, 70)}"
            for i in sorted(plan.items.values(), key=lambda i: -i.size)[:15]
        )
        extra = "" if len(plan.items) <= 15 else f"\n… and {len(plan.items) - 15:,} more"
        warning = (
            "This PERMANENTLY deletes and/or moves the folders in the plan.\n\n"
            f"{preview}{extra}\n\n"
            "Confirm in the next dialog only if you are certain."
        )
        if not messagebox.askokcancel("Apply plan — DANGER", warning, icon="warning"):
            return
        if messagebox.askyesno(
            "Final confirmation",
            "Progress will be shown in the status bar and Check / dry run tab. "
            "Continue and APPLY now?",
            icon="warning",
        ):
            self._apply_manifest(path, len(plan.items), clear_on_success=False)

    # -------------------------------------------------- image sort (optional)
    def _imagesort_append(self, text: str, tag: Optional[str] = None) -> None:
        if not hasattr(self, "is_text"):
            return
        self.is_text.configure(state="normal")
        if tag:
            self.is_text.insert("end", text, tag)
        else:
            self.is_text.insert("end", text)
        self.is_text.see("end")
        self.is_text.configure(state="disabled")

    def imagesort_check_setup(self, quiet: bool = False) -> dict:
        models_dir = self.imagesort_models_var.get().strip() or None
        try:
            status = imagesort.check_environment(models_dir)
        except Exception as exc:  # noqa: BLE001 - defensive: keep the GUI usable
            status = {
                "ready": False,
                "models_dir": str(imagesort.resolve_models_dir(models_dir)),
                "missing_packages": [],
                "missing_models": [],
                "commands": [],
                "hint": str(exc),
            }
        if not hasattr(self, "is_text"):
            return status
        self._imagesort_append("Setup check\n", "head")
        self._imagesort_append(f"Models folder: {status['models_dir']}\n")
        if status["ready"]:
            self._imagesort_append(
                "READY — optional Python packages and ONNX model files are available.\n", "ok"
            )
            self.imagesort_state_var.set("Setup ready — run 1. Classify.")
        else:
            self._imagesort_append("NOT READY\n", "bad")
            if status["missing_packages"]:
                self._imagesort_append(
                    "Missing packages: " + ", ".join(status["missing_packages"]) + "\n", "bad"
                )
            if status["missing_models"]:
                self._imagesort_append(
                    "Missing model files: " + ", ".join(status["missing_models"]) + "\n", "bad"
                )
            for command in status["commands"]:
                self._imagesort_append(f"  Run: {command}\n", "warn")
            if status.get("hint") and not status["commands"]:
                self._imagesort_append(status["hint"] + "\n", "warn")
            self.imagesort_state_var.set("Setup incomplete — follow the setup notes below.")
        if not quiet:
            self._set_status(
                "Image sort setup ready."
                if status["ready"]
                else "Image sort setup incomplete — see the Image sort tab."
            )
            if self.notebook:
                self.notebook.select(self.imagesort_tab)
        return status

    def imagesort_browse_source(self) -> None:
        initial = self.imagesort_source_var.get().strip() or self.root_var.get().strip()
        chosen = filedialog.askdirectory(
            initialdir=initial if initial and os.path.isdir(initial) else None,
            title="Select source photo folder",
        )
        if chosen:
            self.imagesort_source_var.set(os.path.abspath(chosen))

    def imagesort_browse_dest(self) -> None:
        initial = self.imagesort_dest_var.get().strip()
        chosen = filedialog.askdirectory(
            initialdir=initial if initial and os.path.isdir(initial) else None,
            title="Select archive destination folder (another drive/SD card is fine)",
        )
        if chosen:
            self.imagesort_dest_var.set(os.path.abspath(chosen))

    def imagesort_browse_models(self) -> None:
        initial = self.imagesort_models_var.get().strip()
        chosen = filedialog.askdirectory(
            initialdir=initial if initial and os.path.isdir(initial) else None,
            title="Select ONNX models folder",
        )
        if chosen:
            self.imagesort_models_var.set(os.path.abspath(chosen))

    def imagesort_browse_manifest(self) -> None:
        current = self.imagesort_manifest_var.get().strip()
        folder = os.path.dirname(current) if current else ""
        chosen = filedialog.asksaveasfilename(
            title="Choose image-sort manifest file",
            defaultextension=".jsonl",
            initialfile=os.path.basename(current) if current else "manifest.jsonl",
            initialdir=folder if folder and os.path.isdir(folder) else None,
            filetypes=[("JSON Lines manifest", "*.jsonl"), ("All files", "*.*")],
        )
        if chosen:
            self.imagesort_manifest_var.set(os.path.abspath(chosen))

    def _imagesort_set_busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        for button in (self.is_check_btn, self.is_classify_btn, self.is_dryrun_btn):
            button.configure(state=state)
        if busy:
            self.is_apply_btn.configure(state="disabled")
        else:
            self.is_apply_btn.configure(
                state="normal" if self._imagesort_apply_ready() else "disabled"
            )

    def _imagesort_start_worker(self, name: str, worker) -> None:
        if self.imagesorting:
            return
        self.imagesorting = True
        self._imagesort_set_busy(True)
        self.is_progress_bar.configure(mode="determinate", maximum=100, value=0)
        self.imagesort_state_var.set(f"{name}: starting…")
        self._set_status(f"Image sort — {name}…")
        self._imagesort_append(f"\n=== {name} ===\n", "head")

        def run() -> None:
            try:
                result = worker()
                self.q.put(("is_done", name, result))
            except Exception as exc:  # noqa: BLE001 - report in GUI
                self.q.put(("is_error", name, str(exc)))

        threading.Thread(target=run, daemon=True).start()

    def _imagesort_collect_paths(self, need_manifest: bool = False):
        """Validate common source/manifest/dest fields; returns tuple or None."""
        if need_manifest:
            manifest = self.imagesort_manifest_var.get().strip()
            if not manifest:
                messagebox.showwarning("No manifest", "Choose a manifest file path first.")
                return None
            manifest = os.path.abspath(os.path.expanduser(manifest))
            if not os.path.isfile(manifest):
                messagebox.showerror(
                    "Manifest not found",
                    f"Manifest file does not exist:\n{manifest}\n\nRun 1. Classify first.",
                )
                return None
            self.imagesort_manifest_var.set(manifest)
        else:
            manifest = ""
        source = self.imagesort_source_var.get().strip()
        if not source:
            messagebox.showwarning("No source", "Choose a source photo folder first.")
            return None
        source = os.path.abspath(os.path.expanduser(source))
        if not os.path.isdir(source):
            messagebox.showerror("Invalid source", f"Not a folder:\n{source}")
            return None
        self.imagesort_source_var.set(source)
        dest = self.imagesort_dest_var.get().strip()
        if dest:
            dest = os.path.abspath(os.path.expanduser(dest))
            self.imagesort_dest_var.set(dest)
        return manifest, source, dest

    @staticmethod
    def _imagesort_key(manifest: str, source: str, dest: str) -> tuple:
        try:
            digest = imagesort.sha256_file(manifest)
        except OSError:
            digest = ""
        return (
            os.path.normcase(manifest),
            os.path.normcase(source),
            os.path.normcase(dest),
            digest,
        )

    def _imagesort_apply_ready(self) -> bool:
        """Apply is enabled only when paths and manifest content match the last dry run."""
        last = self.imagesort_last_dryrun
        if not isinstance(last, dict) or not last.get("key"):
            return False
        manifest = self.imagesort_manifest_var.get().strip()
        source = self.imagesort_source_var.get().strip()
        dest = self.imagesort_dest_var.get().strip()
        if not (manifest and source and dest):
            return False
        manifest = os.path.abspath(os.path.expanduser(manifest))
        source = os.path.abspath(os.path.expanduser(source))
        dest = os.path.abspath(os.path.expanduser(dest))
        try:
            return self._imagesort_key(manifest, source, dest) == last.get("key")
        except OSError:
            return False

    def _imagesort_fields_changed(self, *_args) -> None:
        if getattr(self, "imagesorting", False) or not hasattr(self, "is_apply_btn"):
            return
        if not self._imagesort_apply_ready():
            self.imagesort_last_dryrun = None
        self.is_apply_btn.configure(
            state="normal" if self._imagesort_apply_ready() else "disabled"
        )

    def _imagesort_tab_changed(self, *_args) -> None:
        """Recheck manifest hash/fields whenever the user returns to the tab."""
        if getattr(self, "imagesorting", False) or not hasattr(self, "is_apply_btn"):
            return
        if not self._imagesort_apply_ready():
            self.imagesort_last_dryrun = None
        self.is_apply_btn.configure(
            state="normal" if self._imagesort_apply_ready() else "disabled"
        )

    def imagesort_classify(self) -> None:
        if self.imagesorting:
            return
        collected = self._imagesort_collect_paths(need_manifest=False)
        if not collected:
            return
        _manifest, source, _dest = collected
        manifest = self.imagesort_manifest_var.get().strip()
        if not manifest:
            messagebox.showwarning("No manifest", "Choose a manifest file path first.")
            return
        manifest = os.path.abspath(os.path.expanduser(manifest))
        self.imagesort_manifest_var.set(manifest)
        summary_path = str(pathlib.Path(manifest).with_suffix("")) + ".summary.json"
        models = self.imagesort_models_var.get().strip() or None
        self.imagesort_last_dryrun = None

        def worker():
            rows, summary = imagesort.classify_images(
                source,
                manifest,
                summary_path=summary_path,
                models_dir=models,
                progress=lambda done, total: self.q.put(
                    ("is_progress", "Classify", done, total)
                ),
            )
            return {
                "action": "classify",
                "summary": summary,
                "manifest": manifest,
                "summary_path": summary_path,
                "source": source,
                "rows": len(rows),
            }

        self._imagesort_start_worker("Classify", worker)

    def imagesort_dry_run(self) -> None:
        if self.imagesorting:
            return
        collected = self._imagesort_collect_paths(need_manifest=True)
        if not collected:
            return
        manifest, source, dest = collected
        if not dest:
            messagebox.showwarning("No destination", "Choose an archive destination folder first.")
            return
        problem = imagesort.destination_problem(source, dest)
        if problem:
            messagebox.showerror("Invalid destination", problem)
            return
        key = self._imagesort_key(manifest, source, dest)

        def worker():
            result = imagesort.archive_images(
                manifest,
                source,
                dest,
                apply=False,
                keep_labels=imagesort.DEFAULT_KEEP_LABELS,
                progress=lambda done, total: self.q.put(
                    ("is_progress", "Dry-run archive", done, total)
                ),
            )
            output = {k: v for k, v in result.items() if k != "items"}
            output["action"] = "dry_run"
            output["key"] = key
            output["manifest"] = manifest
            return output

        self.imagesort_last_dryrun = None
        self._imagesort_start_worker("Dry-run archive", worker)

    def imagesort_apply(self) -> None:
        if self.imagesorting:
            return
        collected = self._imagesort_collect_paths(need_manifest=True)
        if not collected:
            return
        manifest, source, dest = collected
        if not dest:
            messagebox.showwarning("No destination", "Choose an archive destination folder first.")
            return
        problem = imagesort.destination_problem(source, dest)
        if problem:
            messagebox.showerror("Invalid destination", problem)
            return
        key = self._imagesort_key(manifest, source, dest)
        last = self.imagesort_last_dryrun
        if (
            not isinstance(last, dict)
            or last.get("key") != key
            or not self._imagesort_apply_ready()
        ):
            messagebox.showinfo(
                "Dry run first",
                "Run 2. Dry-run archive with the same manifest, source folder and destination "
                "first. It previews exactly what would move. If the manifest, source or "
                "destination changed, run the dry run again.",
            )
            return
        warning = (
            "This will MOVE non-person images from:\n"
            f"  {source}\nto:\n  {dest}\\<category>\\<original path>\n\n"
            "PERSON and unreadable images always stay in the source folder.\n"
            "Existing files in the destination are never overwritten.\n\n"
            "There is no undo for moves. Continue?"
        )
        if not messagebox.askokcancel("Apply image archive — confirm", warning, icon="warning"):
            return
        journal = str(pathlib.Path(manifest).with_suffix("")) + ".journal.jsonl"
        self.imagesort_last_dryrun = None

        def worker():
            result = imagesort.archive_images(
                manifest,
                source,
                dest,
                apply=True,
                keep_labels=imagesort.DEFAULT_KEEP_LABELS,
                journal_path=journal,
                progress=lambda done, total: self.q.put(
                    ("is_progress", "Apply archive", done, total)
                ),
            )
            output = {k: v for k, v in result.items() if k != "items"}
            output["action"] = "apply"
            output["key"] = key
            output["manifest"] = manifest
            output["journal"] = journal
            return output

        self._imagesort_start_worker("Apply archive", worker)

    def _finish_imagesort(self, name: str, result: dict) -> None:
        self.imagesorting = False
        try:
            self._apply_imagesort_result(name, result)
        finally:
            self._imagesort_set_busy(False)

    def _apply_imagesort_result(self, name: str, result: dict) -> None:
        action = result.get("action")
        if action == "classify":
            summary = result.get("summary", {})
            self.imagesort_manifest_path = result.get("manifest")
            self.imagesort_last_dryrun = None
            total = int(summary.get("total", 0))
            counts = summary.get("counts", {})
            gib = summary.get("GiB_by_label", {})
            self.is_progress_bar.configure(maximum=max(total, 1), value=total)
            lines = [
                f"Classified {total:,} image(s); no files were moved.",
                f"Manifest: {result.get('manifest')}",
                f"Summary:  {result.get('summary_path')}",
                "Categories:",
            ]
            for label in sorted(counts):
                lines.append(f"  {label}: {counts[label]:,} ({gib.get(label, 0):.3f} GiB)")
            self._imagesort_append("\n".join(lines) + "\n", "ok")
            self.imagesort_summary_var.set(
                f"{total:,} classified — {counts.get(imagesort.PERSON_LABEL, 0):,} kept as PERSON"
            )
            self.imagesort_state_var.set("Classify done — review, then 2. Dry-run archive.")
            self._set_status(f"Image classify done: {total:,} image(s); no files moved.")
            top = ", ".join(f"{k}={v:,}" for k, v in sorted(counts.items()))
            messagebox.showinfo(
                "Classify complete",
                f"Classified {total:,} image(s). No files were moved.\n\n{top}\n\n"
                "Next: click 2. Dry-run archive to preview moves.",
            )
            return
        if action in ("dry_run", "apply"):
            counts = result.get("counts", {})
            apply = action == "apply"
            total = int(result.get("total", 0))
            self.is_progress_bar.configure(maximum=max(total, 1), value=total)
            if apply:
                self.imagesort_last_dryrun = None
                lines = [
                    f"Apply result: moved={counts.get('move', 0):,}, "
                    f"kept={counts.get('skip_keep', 0):,}, "
                    f"existing skipped={counts.get('skip_exists', 0):,}, "
                    f"missing={counts.get('missing', 0):,}, errors={counts.get('error', 0):,}",
                    f"Journal: {result.get('journal', '')}",
                ]
                tag = "ok" if counts.get("error", 0) == 0 else "warn"
                self._imagesort_append("\n".join(lines) + "\n", tag)
                self.imagesort_summary_var.set(
                    f"Applied: {counts.get('move', 0):,} moved, "
                    f"{counts.get('error', 0):,} error(s)"
                )
                self.imagesort_state_var.set("Apply done — disk refreshed.")
                self._set_status(
                    f"Image archive applied: {counts.get('move', 0):,} moved, "
                    f"{counts.get('error', 0):,} error(s)."
                )
                self._refresh_disk()
                if counts.get("error", 0) or counts.get("missing", 0):
                    messagebox.showwarning(
                        "Archive finished with notes",
                        f"moved={counts.get('move', 0):,}  kept={counts.get('skip_keep', 0):,}  "
                        f"skipped(existing)={counts.get('skip_exists', 0):,}  "
                        f"missing={counts.get('missing', 0):,}  "
                        f"errors={counts.get('error', 0):,}\n\n"
                        f"See the Image sort tab for details.\nJournal: {result.get('journal', '')}",
                    )
                else:
                    messagebox.showinfo(
                        "Archive applied",
                        f"moved={counts.get('move', 0):,}  kept={counts.get('skip_keep', 0):,}  "
                        f"skipped(existing)={counts.get('skip_exists', 0):,}\n\n"
                        "PERSON and unreadable images stayed in the source folder.\n"
                        f"Journal: {result.get('journal', '')}",
                    )
            else:
                self.imagesort_last_dryrun = {
                    "key": result.get("key"),
                    "manifest": result.get("manifest", ""),
                    "source": result.get("source", ""),
                    "dest": result.get("dest", ""),
                }
                lines = [
                    "DRY RUN ONLY — no files were moved.",
                    f"Would move: {counts.get('move', 0):,}",
                    f"Stayed (PERSON / 10_Unreadable): {counts.get('skip_keep', 0):,}",
                    f"Already exists at destination (would skip): {counts.get('skip_exists', 0):,}",
                    f"Missing source: {counts.get('missing', 0):,}",
                    f"Errors: {counts.get('error', 0):,}",
                ]
                if counts.get("missing", 0) or counts.get("error", 0) or counts.get("skip_exists", 0):
                    lines.append(
                        "Note: missing/errors are skipped; existing destination files are never overwritten."
                    )
                tag = "ok" if not (counts.get("missing", 0) or counts.get("error", 0)) else "warn"
                self._imagesort_append("\n".join(lines) + "\n", tag)
                self.imagesort_summary_var.set(
                    f"Dry run: {counts.get('move', 0):,} would move, "
                    f"{counts.get('skip_keep', 0):,} stay"
                )
                self.imagesort_state_var.set(
                    "Dry-run done — review, then 3. Apply archive if OK."
                )
                self._set_status(
                    f"Image dry run: {counts.get('move', 0):,} would move, "
                    f"{counts.get('skip_keep', 0):,} stay, "
                    f"{counts.get('skip_exists', 0):,} already exist."
                )
                messagebox.showinfo(
                    "Dry run complete",
                    "Nothing was moved.\n\n"
                    f"Would move: {counts.get('move', 0):,}\n"
                    f"Stayed (PERSON/unreadable): {counts.get('skip_keep', 0):,}\n"
                    f"Already exists (skipped): {counts.get('skip_exists', 0):,}\n"
                    f"Missing source: {counts.get('missing', 0):,}\n"
                    f"Errors: {counts.get('error', 0):,}\n\n"
                    "If this looks right, click 3. Apply archive…",
                )

    def _finish_imagesort_error(self, name: str, message: str) -> None:
        self.imagesorting = False
        self._imagesort_set_busy(False)
        self.imagesort_state_var.set(f"{name} failed — see log below.")
        self._imagesort_append(f"{name} failed: {message}\n", "bad")
        self._set_status(f"Image sort — {name} failed: {message[:120]}")
        messagebox.showerror(f"{name} failed", message)

    # ----------------------------------------------------------------- misc
    def _set_status(self, message: str) -> None:
        self.status_var.set(message)

    def _build_status(self) -> None:
        bar = ttk.Frame(self, padding=(12, 5))
        bar.pack(side="bottom", fill="x")
        self.apply_var = tk.IntVar(value=0)
        self.apply_bar = ttk.Progressbar(
            bar, mode="determinate", length=180, variable=self.apply_var, maximum=1
        )
        self.apply_bar.pack(side="right", padx=(8, 0))
        ttk.Label(bar, textvariable=self.status_var, anchor="w").pack(
            side="left", fill="x", expand=True
        )

    def _update_all(self) -> None:
        self._refresh_plan_ui()
        self._update_dashboard()

    def show_help(self) -> None:
        messagebox.showinfo(
            "How to use",
            "1. Choose a root folder and click Scan (F5).\n"
            "2. Click a folder to drill down; click column headers to sort.\n"
            "3. Right-click items and choose Mark for Delete or Mark for Move.\n"
            "   Moves need a group with a target folder (see 'Move groups' tab).\n"
            "4. Watch the Live dashboard for real disk free + projected free.\n"
            "5. After importing a JSON/CSV plan, a dry run check runs automatically.\n"
            "   Run it any time with Ctrl+D: it checks source existence, target\n"
            "   writability, locked/system files and compares with an existing\n"
            "   destination folder. See the 'Check / dry run' tab.\n"
            "   Use 'Remove problem items' / 'Remove missing sources' to clean the\n"
            "   plan. 'Enable MERGE' lets moves continue when the destination\n"
            "   already exists: only changed files are copied, extra files are kept.\n"
            "6. Export HTML (Ctrl+H) or a JSON / CSV / PowerShell plan.\n"
            "7. Apply now… shows live progress in the status bar. The PowerShell\n"
            "   script is dry-run by default; add -Execute to apply.\n"
            "8. Image sort (AI) tab: optional local photo sorter. Click Check setup,\n"
            "   then 1. Classify (no moves), 2. Dry-run archive, 3. Apply archive.\n"
            "   PERSON and unreadable images always stay in the source folder.\n"
            "9. CLI: python -m zfoldersize scan ROOT -o report.html\n"
            "   Image sort CLI: python -m zfoldersize imagesort --help",
        )

    def show_about(self) -> None:
        messagebox.showinfo(
            "About",
            f"zfoldersize v{__version__}\n\n"
            "A dependency-free disk & folder size explorer with HTML reports,\n"
            "what-if delete/move planning and live disk monitoring.\n"
            "Includes an optional local deterministic image sorter\n"
            "(YuNet + quantized CLIP ONNX; extra packages/models needed).\n\n"
            "Python 3.9+ and tkinter (included with Python).",
        )


def run(root_path: str = "") -> None:
    app = FolderSizeApp(root_path)
    app.mainloop()


if __name__ == "__main__":
    run()
