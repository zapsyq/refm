"""BPM 分析"""

from __future__ import annotations

from pathlib import Path
import numpy as np

from refm.application.errors import AnalysisError
from refm.domain.bpm import BpmResult
from refm.engines.pyav import AudioDecodeError, decode_mono


def estimate_bpm(
    path: str | Path,
    sample_rate: int = 22050,
) -> BpmResult:
    """估计 BPM 和拍点"""
    try:
        import librosa
    except ImportError as exc:
        raise AnalysisError("缺少 librosa 库") from exc

    try:
        y = decode_mono(path, sample_rate)
    except AudioDecodeError as exc:
        raise AnalysisError(str(exc)) from exc

    if y.size == 0:
        raise AnalysisError("该音频为空")

    # 去掉首尾静音，避免静音片段干扰节拍
    trimmed, trim_index = librosa.effects.trim(y, top_db=40)
    if trimmed.size == 0:
        raise AnalysisError("无有效音频数据")
    # 拍点补偿
    trim_offset_sec = float(trim_index[0]) / sample_rate

    tempo, beats = librosa.beat.beat_track(y=trimmed, sr=sample_rate, units="time")
    # 必须返回一维数组
    bpm = float(np.atleast_1d(tempo)[0]) if np.size(tempo) else 0.0

    # 原曲拍点应为裁剪后音频的拍点加补偿量
    beats = [float(beat) + trim_offset_sec for beat in beats]

    return BpmResult(
        bpm=round(bpm, 2),
        beat_count=int(len(beats)),
        beats=[round(float(beat), 3) for beat in beats],
    )
