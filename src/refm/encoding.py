"""UTF-8 编码设置"""

from __future__ import annotations

import os
import sys


def configure_stdio() -> None:
    """把标准输出和标准错误设成 UTF-8"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def utf8_env() -> dict[str, str]:
    """返回带 UTF-8 输出设置的子进程环境"""
    return {**os.environ, "PYTHONIOENCODING": "utf-8"}