"""工作区路径"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _default_workspace() -> Path:
    """默认工作区放在用户数据目录, 不写进项目"""
    if sys.platform == "win32":
        # 优先使用 Windows 的本地数据目录
        base = os.environ.get("LOCALAPPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        base = os.environ.get("XDG_DATA_HOME")
        root = Path(base) if base else Path.home() / ".local" / "share"
    return root / "refm"


def resolve_workspace(value: str | Path | None = None) -> Path:
    """解析工作区: 参数 > 环境变量 > 平台默认目录"""
    if value is not None:
        return Path(value).expanduser()

    env = os.environ.get("REFM_WORKSPACE")
    if env:
        return Path(env).expanduser()

    return _default_workspace()