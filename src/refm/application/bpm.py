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
) -> BpmResult:
    """估计 BPM 和拍点"""
    if engine not in {"librosa", "muscriptor"}:
        raise AnalysisError(f"未知引擎: {engine}")

    try:
        if engine == "muscriptor":
            bpm, beats = estimate_bpm_muscriptor(path)
            model_name = MUSCRIPTOR_BPM_MODEL
        else:
            bpm, beats = estimate_bpm_librosa(path, sample_rate)
            model_name = LIBROSA_MODEL
    except (BpmError, MuscriptorError) as exc:
        raise AnalysisError(str(exc)) from exc

    return BpmResult(
        model=model_name,
        bpm=bpm,
        beat_count=len(beats),
        beats=beats,
    )
