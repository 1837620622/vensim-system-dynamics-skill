"""控制台输出编码保护：Windows/Wine 管道默认 cp1252 等 ANSI 代码页时，中文 JSON/日志不再崩溃。"""

from __future__ import annotations

import sys


def configure_stdio() -> None:
    """把 stdout/stderr 切到 UTF-8；不可重配（如 StringIO）时静默跳过。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError, AttributeError):
            continue
