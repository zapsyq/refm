"""歌曲段落分析"""

from __future__ import annotations

from pathlib import Path

from refm.application.beats import load_beats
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

    beats, _ = load_beats(workspace, song_id)
    try:
        return analyze_audio(audio_path, beats, stems)
    except StructureError as exc:
        raise AnalysisError(str(exc)) from exc
