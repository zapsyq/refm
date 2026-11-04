"""BPM 与调性分析"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

# Krumhansl-Schmuckler 调性模板
MAJOR_PROFILE = np.array(
    [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
)
MINOR_PROFILE = np.array(
    [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
)
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


class AnalysisError(Exception):
    """分析失败"""


@dataclass(frozen=True)
class HarmonyResult:
    """BPM、拍点和调性结果"""

    bpm: float
    beat_count: int
    beats: list[float]
    tonic: str
    mode: str
    confidence: float
    duration_sec: float
    trim_offset_sec: float


def load_mono(path: str | Path, sample_rate: int = 22050) -> np.ndarray:
    """用 PyAV 解码成单声道 float32, 并重采样到指定采样率"""
    audio_path = Path(path).expanduser()

    try:
        import av
    except ImportError as exc:
        raise AnalysisError("缺少 PyAV 库") from exc

    try:
        with av.open(str(audio_path)) as container:
            stream = next((item for item in container.streams if item.type == "audio"), None)
            if stream is None:
                raise AnalysisError("文件中无音频流")

            resampler = av.AudioResampler(format="fltp", layout="mono", rate=sample_rate)
            chunks = []
            for frame in container.decode(audio=0):
                for output in resampler.resample(frame):
                    chunks.append(output.to_ndarray())
            for output in resampler.resample(None):
                chunks.append(output.to_ndarray())
    except AnalysisError:
        raise
    except Exception as exc:
        raise AnalysisError(f"无法解码音频: {exc}") from exc

    if not chunks:
        raise AnalysisError("未解码出音频数据")

    # 0是声道, 1是时间, 按时间顺序排序数据块
    data = np.concatenate(chunks, axis=1)
    # 如果是多声道音频，只取第一声道
    mono = data[0] if data.ndim == 2 else data
    # 返回numpy数组
    return np.asarray(mono, dtype=np.float32)


def estimate_key(chroma: np.ndarray) -> tuple[str, str, float]:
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


def analyze_harmony(path: str | Path, sample_rate: int = 22050) -> HarmonyResult:
    """分析 BPM、拍点和调性"""
    try:
        import librosa
    except ImportError as exc:
        raise AnalysisError("缺少 librosa 库") from exc

    y = load_mono(path, sample_rate)
    if y.size == 0:
        raise AnalysisError("该音频为空")

    # 原曲时长在裁剪前记录，否则会把首尾静音算丢。
    original_duration_sec = len(y) / sample_rate

    # 去掉首尾静音，避免静音片段干扰节拍和调性。
    trimmed, trim_index = librosa.effects.trim(y, top_db=40)
    if trimmed.size == 0:
        raise AnalysisError("无有效音频数据")
    # 拍点补偿
    trim_offset_sec = float(trim_index[0]) / sample_rate
    y = trimmed

    tempo, beats = librosa.beat.beat_track(y=y, sr=sample_rate, units="time")
    # 必须返回一维数组
    bpm = float(np.atleast_1d(tempo)[0]) if np.size(tempo) else 0.0

    # 原曲拍点应为裁剪后音频的拍点加补偿量
    beats = [float(beat) + trim_offset_sec for beat in beats]

    chroma = librosa.feature.chroma_stft(y=y, sr=sample_rate).mean(axis=1)
    tonic, mode, confidence = estimate_key(chroma)

    return HarmonyResult(
        bpm=round(bpm, 2),
        beat_count=int(len(beats)),
        beats=[round(float(beat), 3) for beat in beats],
        tonic=tonic,
        mode=mode,
        confidence=round(confidence, 3),
        duration_sec=round(original_duration_sec, 3),
        trim_offset_sec=round(trim_offset_sec, 3),
    )


def save_harmony(
    result: HarmonyResult,
    song_id: str,
    audio_path: Path,
    workspace: Path,
) -> Path:
    """完整分析结果写入 <workspace>/analysis/<song_id>-harmony.json"""
    analysis_dir = workspace / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    output_path = analysis_dir / f"{song_id}-harmony.json"
    payload = {
        "song_id": song_id,
        "path": str(audio_path),
        **asdict(result),
    }
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output_path
