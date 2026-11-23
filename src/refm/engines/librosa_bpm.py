"""基于 librosa 的 BPM 检测"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from refm.engines.pyav import PyAvError, decode_mono

MODEL = "librosa"


class BpmError(Exception):
    """BPM 检测失败"""


def _ensure_available():
    """确认 librosa 可用"""
    try:
        import librosa
    except ImportError as exc:
        raise BpmError("缺少 librosa 库") from exc
    return librosa


def estimate_bpm(
    path: str | Path,
    sample_rate: int = 22050,
) -> tuple[float, list[float]]:
    """估计 BPM 和拍点"""
    librosa = _ensure_available()

    try:
        y = decode_mono(path, sample_rate)
    except PyAvError as exc:
        raise BpmError(str(exc)) from exc

    if y.size == 0:
        raise BpmError("该音频为空")

    # 去掉首尾静音，避免静音片段干扰节拍
    trimmed, trim_index = librosa.effects.trim(y, top_db=40)
    if trimmed.size == 0:
        raise BpmError("无有效音频数据")
    # 拍点补偿
    trim_offset_sec = float(trim_index[0]) / sample_rate

    tempo, beats = librosa.beat.beat_track(y=trimmed, sr=sample_rate, units="time")
    # 必须返回一维数组
    bpm = float(np.atleast_1d(tempo)[0]) if np.size(tempo) else 0.0

    # 原曲拍点应为裁剪后音频的拍点加补偿量
    beats = [float(beat) + trim_offset_sec for beat in beats]

    return round(bpm, 2), [round(float(beat), 3) for beat in beats]
