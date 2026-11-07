"""分轨分析"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from refm.application.errors import AnalysisError
from refm.domain.stems import StemResult
from refm.engines.demucs import MODEL, STEM_NAMES, DemucsError, separate


def separate_stems(path: str | Path, song_id: str, workspace: Path) -> StemResult:
    """分离四轨并写入工作区"""
    output_dir = workspace / "stems" / song_id
    output_dir.mkdir(parents=True, exist_ok=True)

    # 临时目录放在输出目录下, 保证移动到最终位置是同盘原子操作
    # 分轨是目录树, 用TemporaryDirectory包成一个临时目录
    with tempfile.TemporaryDirectory(dir=output_dir) as temp_dir:
        try:
            stems = separate(path, temp_dir)
        except DemucsError as exc:
            raise AnalysisError(str(exc)) from exc

        final: dict[str, str] = {}
        try:
            for name in STEM_NAMES:
                target = output_dir / f"{name}.wav"
                os.replace(stems[name], target)
                final[name] = str(target)
        except OSError as exc:
            raise AnalysisError(f"写入分轨失败: {exc}") from exc

    return StemResult(model=MODEL, stems=final)
