"""Self-contained, drill-down HTML report generation."""

from __future__ import annotations

import html
import os
import sys
from typing import Optional

from .model import DiskUsage, ScanResult
from .planner import Plan
from .utils import escape_attr, human_size, percent

_CSS = """
:root{
  --bg:#0f1420; --panel:#182033; --panel2:#212b42; --line:#2c3954;
  --text:#e8edf7; --muted:#9aa8c2; --accent:#57b6ff; --good:#48d597;
  --warn:#ffc46b; --bad:#ff6b7a;
}
@media (prefers-color-scheme: light){
  :root{ --bg:#f5f7fb; --panel:#fff; --panel2:#eef2f9; --line:#d7deea;
         --text:#1d2637; --muted:#66738c; --accent:#1668c4; --good:#0f8f5f;
         --warn:#a86a00; --bad:#c93446; }
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
     font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:1280px;margin:0 auto;padding:28px 22px 60px}
header h1{margin:0 0 4px;font-size:26px;letter-spacing:-.4px}
header .sub{color:var(--muted);word-break:break-all}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));
       gap:12px;margin:22px 0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.card .label{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.6px}
.card .value{font-size:22px;font-weight:650;margin-top:5px;word-break:break-all}
.card.used .value{color:var(--warn)} .card.free .value{color:var(--good)}
.card.projected .value{color:var(--accent)}
section.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;
       padding:16px 18px;margin:16px 0}
section.panel h2{margin:0 0 12px;font-size:17px}
.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
input[type=search]{flex:1;min-width:220px;background:var(--panel2);color:var(--text);
  border:1px solid var(--line);border-radius:8px;padding:9px 12px;font-size:14px}
button{background:var(--panel2);color:var(--text);border:1px solid var(--line);
  border-radius:8px;padding:8px 12px;cursor:pointer;font-size:13px}
button:hover{border-color:var(--accent)}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{text-align:left;padding:7px 9px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600;position:sticky;top:0;background:var(--panel)}
td.num,th.num{text-align:right;white-space:nowrap}
.badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700}
.badge.delete{background:rgba(255,107,122,.16);color:var(--bad)}
.badge.move{background:rgba(87,182,255,.16);color:var(--accent)}
.path{color:var(--muted);font-size:12px;word-break:break-all}
ul.tree,ul.tree ul{list-style:none;margin:0;padding:0}
ul.tree ul{margin-left:20px;border-left:1px dashed var(--line);padding-left:12px}
li{margin:1px 0}
details>summary{cursor:pointer;list-style:none}
details>summary::-webkit-details-marker{display:none}
.row{display:grid;grid-template-columns:minmax(200px,2.2fr) 100px 130px minmax(140px,1.2fr);
  gap:10px;align-items:center;padding:5px 9px;border-radius:7px}
.row:hover{background:var(--panel2)}
.row.file{color:var(--muted)}
details>summary .row:hover{background:var(--panel2)}
.name{display:flex;gap:7px;align-items:center;min-width:0}
.name span.txt{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ico{flex:none}
.size{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
.bar{height:8px;background:var(--panel2);border-radius:6px;overflow:hidden}
.bar i{display:block;height:100%;min-width:2px;border-radius:6px;
  background:linear-gradient(90deg,var(--accent),var(--good))}
.meta{color:var(--muted);font-size:12px;white-space:nowrap}
footer{color:var(--muted);font-size:12px;margin-top:24px;border-top:1px solid var(--line);padding-top:12px}
.empty{color:var(--muted);padding:18px 4px}
h3.tiny{margin:18px 0 8px;font-size:13px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px}
@media(max-width:760px){.row{grid-template-columns:1fr 90px}.bar,.meta{display:none}}
"""

_JS = """
(function(){
  var items = Array.prototype.slice.call(document.querySelectorAll('#tree li'));
  function applyFilter(){
    var q = (document.getElementById('search').value||'').trim().toLowerCase();
    for(var i=items.length-1;i>=0;i--){
      var li=items[i];
      var self = (li.getAttribute('data-name')||'').toLowerCase().indexOf(q)>=0;
      var child = false;
      var kids = li.querySelectorAll('li');
      for(var j=0;j<kids.length;j++){ if(kids[j].getAttribute('data-visible')==='1'){child=true;break;} }
      var show = !q || self || child;
      li.setAttribute('data-visible', show?'1':'0');
      li.style.display = show ? '' : 'none';
      if(q && show){ var d=li.querySelector(':scope > details'); if(d) d.open=true; }
    }
  }
  document.getElementById('search').addEventListener('input', applyFilter);
  window.zfExpandAll=function(){document.querySelectorAll('#tree details').forEach(function(d){d.open=true;});};
  window.zfCollapseAll=function(){document.querySelectorAll('#tree details').forEach(function(d){d.open=false;});};
})();
"""


def _card(label: str, value: str, css_class: str = "") -> str:
    cls = f" {css_class}" if css_class else ""
    return (
        f'<div class="card{cls}"><div class="label">{html.escape(label)}</div>'
        f'<div class="value">{html.escape(value)}</div></div>'
    )


def _render_node(node, root_size: int, out: list[str], depth: int = 0) -> None:
    if depth > 512:  # safety valve; scanners rarely produce deeper trees
        return
    name_attr = escape_attr(node.name)
    path_attr = escape_attr(node.path)
    pct = percent(node.size, root_size)
    bar_width = min(100.0, max(0.4, pct))
    size_text = human_size(node.size)
    pct_text = f"{pct:.2f}% of root" if depth else "100% of scan"
    meta = (
        f"{node.file_count:,} files · {node.dir_count:,} subfolders · {pct_text}"
        if node.is_dir
        else "file"
    )
    if node.error:
        meta += f" · ⚠ {html.escape(node.error)}"
    icon = "📁" if node.is_dir else "📄"
    row = (
        '<div class="row">'
        f'<div class="name"><span class="ico">{icon}</span>'
        f'<span class="txt" title="{path_attr}">{html.escape(node.name)}</span></div>'
        f'<div class="size">{size_text}</div>'
        f'<div class="bar"><i style="width:{bar_width:.4f}%"></i></div>'
        f'<div class="meta">{meta}</div>'
        "</div>"
    )
    out.append(f'<li data-name="{name_attr}" data-visible="1">')
    if node.is_dir and node.children:
        opened = " open" if depth < 1 else ""
        out.append(f"<details{opened}><summary>{row}</summary><ul>")
        for child in node.children:
            _render_node(child, root_size, out, depth + 1)
        out.append("</ul></details>")
    else:
        out.append(row.replace('class="row"', 'class="row file"', 1))
    out.append("</li>")


def generate_html(
    scan: ScanResult,
    *,
    plan: Optional[Plan] = None,
    disk: Optional[DiskUsage] = None,
    title: str = "zfoldersize report",
) -> str:
    """Build a standalone HTML document (no external CSS/JS/assets)."""
    old_limit = sys.getrecursionlimit()
    if old_limit < 20000:
        sys.setrecursionlimit(20000)
    stats = scan.stats
    root_size = stats.total_size
    projected = plan.projected_free(disk) if (plan and disk) else None
    sim = plan.simulate() if plan else None

    parts: list[str] = []
    parts.append("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">")
    parts.append('<meta name="viewport" content="width=device-width,initial-scale=1">')
    parts.append(f"<title>{html.escape(title)}</title><style>{_CSS}</style></head><body>")
    parts.append('<div class="wrap">')
    parts.append(f"<header><h1>{html.escape(title)}</h1>")
    parts.append(
        f'<div class="sub">Scanned: <b>{html.escape(stats.root)}</b> · '
        f"{html.escape(stats.scanned_at)} · scanned in {stats.elapsed_seconds:.2f}s</div></header>"
    )

    cards = [
        _card("Total size", human_size(root_size)),
        _card("Folders", f"{stats.dir_count:,}"),
        _card("Files", f"{stats.file_count:,}"),
    ]
    if disk is not None:
        cards += [
            _card(f"Disk {html.escape(disk.path)} — capacity", human_size(disk.total)),
            _card("Disk used", human_size(disk.used), "used"),
            _card("Disk free now", human_size(disk.free), "free"),
        ]
    if projected is not None:
        cards.append(_card("Projected free (what-if)", human_size(projected), "projected"))
    if stats.errors:
        cards.append(_card("Unreadable items", f"{len(stats.errors):,}", ""))
    parts.append('<section class="cards">' + "".join(cards) + "</section>")

    if plan is not None and sim is not None:
        parts.append('<section class="panel"><h2>What-if plan</h2>')
        if not plan.items:
            parts.append(
                '<div class="empty">No folders marked yet. In the GUI, right-click a folder '
                "to mark it for delete or move, then export this report.</div>"
            )
        else:
            summary = (
                f"{sim.delete_count:,} delete · {sim.move_count:,} move · "
                f"planned size {human_size(plan.total_size)}"
            )
            if disk is not None:
                drive = os.path.splitdrive(os.path.abspath(disk.path))[0] or os.sep
                net = sim.net_for_drive(drive.upper() if os.name == "nt" else drive)
                summary += f" · net change on this drive: {human_size(net)}"
            parts.append(f'<div class="sub" style="margin-bottom:10px">{html.escape(summary)}</div>')
            parts.append(
                "<table><thead><tr><th>Action</th><th>Path</th><th class=\"num\">Size</th>"
                "<th>Destination</th></tr></thead><tbody>"
            )
            for item in sorted(plan.items.values(), key=lambda i: (-i.size, i.path.lower())):
                badge_cls = "delete" if item.action == "delete" else "move"
                badge = f'<span class="badge {badge_cls}">{item.action.upper()}</span>'
                dest = html.escape(item.target or "—")
                group = f" ({html.escape(item.group)})" if item.group else ""
                merge_note = (
                    ' <span class="badge move">MERGE</span>'
                    if getattr(item, "force_merge", False) else ""
                )
                parts.append(
                    f"<tr><td>{badge}</td><td>{html.escape(item.path)}</td>"
                    f'<td class="num">{human_size(item.size)}</td>'
                    f"<td>{dest}{group}{merge_note}</td></tr>"
                )
            parts.append("</tbody></table>")
            if sim.warnings:
                parts.append('<h3 class="tiny">Notes</h3><ul>')
                for warning in sim.warnings[:25]:
                    parts.append(f"<li>{html.escape(warning)}</li>")
                parts.append("</ul>")
        parts.append("</section>")

    if stats.errors:
        parts.append('<section class="panel"><h2>Unreadable items</h2><ul>')
        for error in stats.errors[:40]:
            parts.append(f"<li>{html.escape(error)}</li>")
        if len(stats.errors) > 40:
            parts.append(f"<li>… and {len(stats.errors) - 40:,} more</li>")
        parts.append("</ul></section>")

    parts.append('<section class="panel"><h2>Folder tree (click to drill down)</h2>')
    parts.append(
        '<div class="toolbar"><input id="search" type="search" '
        'placeholder="Filter by name…" autocomplete="off">'
        '<button onclick="zfExpandAll()">Expand all</button>'
        '<button onclick="zfCollapseAll()">Collapse all</button></div>'
    )
    parts.append('<ul class="tree" id="tree">')
    _render_node(scan.root_node, root_size, parts)
    parts.append("</ul></section>")
    parts.append(
        "<footer>Generated by zfoldersize · sizes are logical file sizes · "
        "this report is read-only and performs no deletions.</footer>"
    )
    parts.append("</div><script>" + _JS + "</script></body></html>")
    return "\n".join(parts)


def write_html(
    path: str,
    scan: ScanResult,
    *,
    plan: Optional[Plan] = None,
    disk: Optional[DiskUsage] = None,
    title: str = "zfoldersize report",
) -> str:
    path = os.path.abspath(os.path.expanduser(str(path)))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(generate_html(scan, plan=plan, disk=disk, title=title))
    return path
