#!/usr/bin/env python3
"""Launch zfoldersize.

Usage::

    python main.py                  # GUI
    python main.py "E:\\Photos"     # GUI with a pre-filled root
    python main.py scan "E:\\Photos" -o report.html
"""

from zfoldersize.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
