"""BPM 分析"""

from __future__ import annotations

from pathlib import Path

from refm.application.errors import AnalysisError
from refm.domain.bpm import BpmResult
from refm.engines.librosa import MODEL, BpmError, estimate_bpm as estimate_bpm_librosa


def estimate_bpm(
    path: str | Path,
    sample_rate: int = 22050,
) -> BpmResult:
    """估计 BPM 和拍点"""
    try:
        bpm, beats = estimate_bpm_librosa(path, sample_rate)
    except BpmError as exc:
        raise AnalysisError(str(exc)) from exc

    return BpmResult(
        model=MODEL,
        bpm=bpm,
        beat_count=len(beats),
        beats=beats,
    )
