"""基于 Demucs 的分轨"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

MODEL = "htdemucs_ft"
STEM_NAMES = ("vocals", "drums", "bass", "other")


class DemucsError(Exception):
    """Demucs 分轨失败"""


def _ensure_available() -> None:
    """确认 Demucs 已安装"""
    try:
        import demucs  # noqa: F401
    except ImportError as exc:
        raise DemucsError(
            "缺少 Demucs\n"
            "  uv sync"
        ) from exc


def separate(path: str | Path, output_dir: str | Path) -> dict[str, Path]:
    """用 Demucs 分离四轨, 返回各轨路径"""
    _ensure_available()

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    command = [
        sys.executable,
        "-m",
        "demucs.separate",
        "-n",
        MODEL,
        "-d",
        "cpu",
        "-o",
        str(output_dir),
        str(path),
    ]
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise DemucsError(f"Demucs 失败, 退出码 {completed.returncode}")

    track_dir = output_dir / MODEL / Path(path).stem
    stems = {name: track_dir / f"{name}.wav" for name in STEM_NAMES}
    missing = [str(p) for p in stems.values() if not p.is_file()]
    if missing:
        raise DemucsError("Demucs 输出不完整: " + ", ".join(missing))
    return stems
