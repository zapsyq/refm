"""基于 Demucs 的分轨"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

from refm.encoding import utf8_env

MODEL = "htdemucs"
STEM_NAMES = ("vocals", "drums", "bass", "other")
TIMEOUT_SEC = 3600


class DemucsError(Exception):
    """Demucs 分轨失败"""


def _ensure_available() -> None:
    """确认 Demucs 和 demucs.separate 可用"""
    # 本引擎起子进程运行, 故采用importlib检查导入
    try:
        spec = importlib.util.find_spec("demucs.separate")
    except ImportError:
        spec = None

    if spec is None:
        raise DemucsError(
            "缺少 Demucs 库\n"
            "  uv sync"
        )


def separate(path: str | Path, output_dir: str | Path) -> dict[str, Path]:
    """采用 Demucs 分轨, 并返回各轨路径"""
    _ensure_available()

    input_path = Path(path).expanduser()
    if not input_path.is_file():
        raise DemucsError(f"文件不存在: {input_path}")

    # 转换为Path对象
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 设备由 Demucs 自动选择: 有 CUDA 则使用 CUDA, 否则回退 CPU
    command = [
        sys.executable,
        "-m",
        "demucs.separate",
        "-n",
        MODEL,
        "-o",
        str(output_dir),
        str(input_path),
    ]

    # 子进程使用 UTF-8, 避免文件名含非 ASCII 字符时打印失败
    env = utf8_env()

    try:
        completed = subprocess.run(
            command,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SEC,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise DemucsError(f"Demucs 分轨超时 ({TIMEOUT_SEC} 秒)") from exc

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        if len(detail) > 2000:
            detail = detail[-2000:]
        message = f"Demucs 分轨失败, 退出码 {completed.returncode}"
        if detail:
            message += f"\n{detail}"
        raise DemucsError(message)

    # Demucs CLI 输出格式: {output_dir}/{MODEL}/{track}/{stem}.wav
    track_dir = output_dir / MODEL / input_path.stem
    stems = {name: track_dir / f"{name}.wav" for name in STEM_NAMES}
    missing = [str(p) for p in stems.values() if not p.is_file()]
    if missing:
        raise DemucsError("Demucs 未输出完整分轨: " + ", ".join(missing))
    return stems
