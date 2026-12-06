"""读取已保存的拍点结果"""

from __future__ import annotations

import json
from pathlib import Path

from refm.application.errors import AnalysisError


def load_beats(workspace: Path, song_id: str) -> tuple[list[float], str]:
    """读取拍点结果, 返回拍点和音频 sha256"""
    result_path = workspace / "analysis" / f"{song_id}-bpm.json"
    if not result_path.is_file():
        raise AnalysisError("未找到拍点结果, 请先运行 refm bpm")

    try:
        payload = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AnalysisError("读取拍点结果失败, 请重新运行 refm bpm") from exc

    if not isinstance(payload, dict) or payload.get("song_id") != song_id:
        raise AnalysisError("拍点结果与当前音频不匹配, 请重新运行 refm bpm")

    raw = payload.get("beats")
    if not isinstance(raw, list) or len(raw) < 4:
        raise AnalysisError("拍点不足, 请重新运行 refm bpm")

    try:
        beats = [float(value) for value in raw]
    except (TypeError, ValueError) as exc:
        raise AnalysisError("拍点格式无效, 请重新运行 refm bpm") from exc

    if any(right <= left for left, right in zip(beats, beats[1:])):
        raise AnalysisError("拍点非递增, 请重新运行 refm bpm")

    return beats, str(payload.get("sha256", ""))
