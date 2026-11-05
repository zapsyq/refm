"""调性分析"""

from __future__ import annotations

from pathlib import Path
import numpy as np

from refm.application.errors import AnalysisError
from refm.domain.key import KeyResult
from refm.engines.pyav import AudioDecodeError, decode_mono

# Krumhansl-Schmuckler 调性模板
MAJOR_PROFILE = np.array(
    [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
)
MINOR_PROFILE = np.array(
    [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
)
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def key_from_chroma(chroma: np.ndarray) -> tuple[str, str, float]:
    """Krumhansl-Schmuckler模板判断音频调性"""
    # 将numpy中的非数字置零
    chroma = np.nan_to_num(np.asarray(chroma, dtype=np.float64), nan=0.0)
    # 计算向量模长
    norm = float(np.linalg.norm(chroma))
    if norm <= 0:
        return "未知", "unknown", 0.0
    # 计算某方向上的单位向量
    chroma = chroma / norm

    scores: list[tuple[float, int, str]] = []
    for tonic in range(12):
        for mode, profile in (("major", MAJOR_PROFILE), ("minor", MINOR_PROFILE)):
            #升降key, 默认为C大小调
            rotated = np.roll(profile, tonic)
            #计算升降key以后, 某种调性方向的单位向量
            rotated = rotated / np.linalg.norm(rotated)
            scores.append((float(np.dot(chroma, rotated)), tonic, mode))

    scores.sort(key=lambda item: item[0], reverse=True)
    best, second = scores[0], scores[1]
    # 第一名和第二名与差距做置信度差值对比，差值越大越确定
    confidence = max(0.0, min(1.0, (best[0] - second[0]) * 4.0))
    return NOTE_NAMES[best[1]], best[2], confidence


def estimate_key(
    path: str | Path,
    sample_rate: int = 22050,
) -> KeyResult:
    """估计调性"""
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

    chroma = librosa.feature.chroma_stft(y=y, sr=sample_rate).mean(axis=1)
    tonic, mode, confidence = key_from_chroma(chroma)

    return KeyResult(
        tonic=tonic,
        mode=mode,
        confidence=round(confidence, 3),
    )
