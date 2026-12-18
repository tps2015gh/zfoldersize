"""Small shared helpers: formatting, paths, dates."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Optional

_UNITS = ("B", "KB", "MB", "GB", "TB", "PB", "EB")


def human_size(num_bytes: float, binary: bool = True) -> str:
    """Return a human readable size, e.g. ``1.42 GB``.

    ``binary=True`` uses 1024-based units and labels them KB/MB/GB (the
    convention used by most file managers and by ``du -h``).
    """
    try:
        value = float(num_bytes)
    except (TypeError, ValueError):
        return "?"
    base = 1024.0 if binary else 1000.0
    sign = "-" if value < 0 else ""
    value = abs(value)
    unit_index = 0
    while value >= base and unit_index < len(_UNITS) - 1:
        value /= base
        unit_index += 1
    if unit_index == 0:
        return f"{sign}{int(value)} {_UNITS[unit_index]}"
    digits = 0 if value >= 100 else (1 if value >= 10 else 2)
    return f"{sign}{value:.{digits}f} {_UNITS[unit_index]}"


def percent(part: float, total: float) -> float:
    if not total:
        return 0.0
    return (part / total) * 100.0


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def timestamp_slug() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def drive_of(path: str) -> str:
    """Return the drive/volume key for a path (``E:\\`` on Windows, ``/`` elsewhere)."""
    abs_path = os.path.abspath(os.path.expanduser(str(path)))
    split = os.path.splitdrive(abs_path)
    drive = split[0] if split[0] else os.sep
    return drive.upper() if os.name == "nt" else drive


def win_long_path(path: str) -> str:
    """Return a Windows extended-length path (``\\\\?\\...``) when needed.

    Windows file APIs fail on paths longer than 260 characters unless the
    path carries the ``\\\\?\\`` prefix (or long-path support is enabled for
    the system). The prefix disables normalisation, so the path is made
    absolute first and only prefixed when it approaches or exceeds MAX_PATH.
    Non-Windows paths and paths that already have the prefix are unchanged.
    """
    if os.name != "nt":
        return path
    text = str(path)
    if text.startswith("\\\\?\\"):
        return text
    abs_path = os.path.abspath(os.path.expanduser(text))
    if len(abs_path) < 248:
        return abs_path
    if abs_path.startswith("\\\\"):
        return "\\\\?\\UNC\\" + abs_path[2:]
    return "\\\\?\\" + abs_path


def short_path(path: str, max_len: int = 70) -> str:
    """Shorten a path from the middle so it fits in a UI column."""
    path = str(path)
    if len(path) <= max_len:
        return path
    half = (max_len - 3) // 2
    return f"{path[:half]}...{path[-half:]}"


def plural(count: int, singular: str, plural_form: Optional[str] = None) -> str:
    word = singular if count == 1 else (plural_form or singular + "s")
    return f"{count:,} {word}"


def escape_attr(value: str) -> str:
    """Escape a string for use inside a double-quoted HTML attribute."""
    return (
        str(value)
        .replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
