"""歌曲段落分析"""

from __future__ import annotations

import json
from pathlib import Path

from refm.application.errors import AnalysisError
from refm.domain.structure import StructureResult
from refm.engines.structure import STEM_NAMES, StructureError
from refm.engines.structure import analyze as analyze_audio


def _existing_stems(workspace: Path, song_id: str) -> dict[str, Path] | None:
    """如果工作区已有分轨, 返回四条分轨路径"""
    folder = workspace / "stems" / song_id
    stems = {name: folder / f"{name}.wav" for name in STEM_NAMES}
    if all(path.is_file() for path in stems.values()):
        return stems
    return None


def _load_beats(
    workspace: Path,
    song_id: str,
) -> list[float]:
    """读取已保存的拍点, 未找到则报错"""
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
    return beats


def analyze_structure(
    path: str | Path,
    song_id: str,
    workspace: Path,
) -> StructureResult:
    """分析歌曲的段落结构"""
    audio_path = Path(path).expanduser()
    if not audio_path.is_file():
        raise AnalysisError(f"文件不存在: {audio_path}")

    stems = _existing_stems(workspace, song_id)
    if stems is None:
        raise AnalysisError("未找到完整分轨, 请先运行 refm stems")

    beats = _load_beats(workspace, song_id)
    try:
        return analyze_audio(audio_path, beats, stems)
    except StructureError as exc:
        raise AnalysisError(str(exc)) from exc
