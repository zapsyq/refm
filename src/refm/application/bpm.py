"""BPM 分析"""

from __future__ import annotations

from pathlib import Path

from refm.application.errors import AnalysisError
from refm.domain.bpm import BpmResult
from refm.engines.librosa_bpm import MODEL as LIBROSA_MODEL
from refm.engines.librosa_bpm import BpmError, estimate_bpm as estimate_bpm_librosa
from refm.engines.muscriptor import BPM_MODEL as MUSCRIPTOR_BPM_MODEL
from refm.engines.muscriptor import MuscriptorError
from refm.engines.muscriptor import estimate_bpm as estimate_bpm_muscriptor


def estimate_bpm(
    path: str | Path,
    sample_rate: int = 22050,
    engine: str = "librosa",
    workspace: Path | None = None,
    song_id: str | None = None,
    stem: str | None = None,
) -> BpmResult:
    """估计 BPM 和拍点"""
    if engine not in {"librosa", "muscriptor"}:
        raise AnalysisError(f"未知引擎: {engine}")

    audio_path = Path(path).expanduser()
    if stem is not None:
        if workspace is None or song_id is None:
            raise AnalysisError("指定 stem 时必须提供 workspace 和 song_id")
        audio_path = workspace / "stems" / song_id / f"{stem}.wav"
        if not audio_path.is_file():
            raise AnalysisError(f"未找到分轨: {stem}")

    try:
        if engine == "muscriptor":
            bpm, beats = estimate_bpm_muscriptor(audio_path)
            model_name = MUSCRIPTOR_BPM_MODEL
        else:
            bpm, beats = estimate_bpm_librosa(audio_path, sample_rate)
            model_name = LIBROSA_MODEL
    except (BpmError, MuscriptorError) as exc:
        raise AnalysisError(str(exc)) from exc

    return BpmResult(
        model=model_name,
        bpm=bpm,
        beat_count=len(beats),
        beats=beats,
    )
