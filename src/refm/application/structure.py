"""歌曲段落分析"""

from __future__ import annotations

import json
from pathlib import Path

from refm.application.bpm import estimate_bpm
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
    path: Path,
) -> tuple[float, list[float]]:
    """优先复用已保存的 BPM/拍点, 没有就调用 BPM 引擎"""
    result_path = workspace / "analysis" / f"{song_id}-bpm.json"
    if result_path.is_file():
        try:
            payload = json.loads(result_path.read_text(encoding="utf-8"))
            bpm = float(payload["bpm"])
            beats = [float(value) for value in payload["beats"]]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        else:
            if bpm > 0 and len(beats) >= 4:
                return bpm, beats

    result = estimate_bpm(path)
    return result.bpm, [float(value) for value in result.beats]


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

    bpm, beats = _load_beats(workspace, song_id, audio_path)
    try:
        return analyze_audio(audio_path, bpm, beats, stems)
    except StructureError as exc:
        raise AnalysisError(str(exc)) from exc
