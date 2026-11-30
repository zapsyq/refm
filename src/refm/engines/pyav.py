"""基于 PyAV 的音频探测"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


class PyAvError(Exception):
    """PyAV 不可用或处理失败"""


def _ensure_available():
    """确认 PyAV 可用"""
    try:
        import av
    except ImportError as exc:
        raise PyAvError("缺少 PyAV 库") from exc
    return av


@dataclass(frozen=True)
class AudioInfo:
    """音频流基础信息"""

    # 文件格式
    format: str
    # 时长
    duration_sec: float
    # 采样率
    sample_rate: int
    # 声道数
    channels: int
    # 音频编码格式
    codec: str
    # 位深
    bits_per_sample: int | None
    # 采样帧数
    frames: int | None


class AudioProbeError(PyAvError):
    """音频探测失败"""


def probe_audio(path: str | Path) -> AudioInfo:
    """用 PyAV 读取容器和第一条音频流的元数据"""
    audio_path = Path(path).expanduser()

    av = _ensure_available()

    try:
        with av.open(str(audio_path)) as container:
            stream = next((item for item in container.streams if item.type == "audio"), None)
            if stream is None:
                raise AudioProbeError("文件中无音频流")

            codec_context = stream.codec_context
            sample_rate = int(codec_context.sample_rate or 0)

            # 容器时长优先, 保底为音频流自身时长
            duration = 0.0
            if container.duration is not None:
                duration = container.duration / av.time_base
            elif stream.duration is not None and stream.time_base is not None:
                duration = float(stream.duration * stream.time_base)

            suffix = audio_path.suffix.lower()
            lossless = suffix in {".wav", ".flac", ".aiff", ".aif", ".alac"}

            # 位深
            bits_per_sample: int | None = None
            # 总采样数
            total_samples: int | None = None

            if duration <= 0:
                # 有些容器头部没有总时长，只能解码计数
                # 占位格式
                first_format = None
                # 累加采样点数
                decoded_samples = 0
                for frame in container.decode(audio=0):
                    if first_format is None:
                        first_format = frame.format
                    decoded_samples += frame.samples
                total_samples = decoded_samples
                if sample_rate > 0 and decoded_samples > 0:
                    duration = decoded_samples / sample_rate
                if first_format is not None:
                    bits_per_sample = getattr(first_format, "bits", None)
            elif lossless:
                # 无损格式解一帧拿位深, 有损格式不解码位深
                try:
                    frame = next(container.decode(audio=0), None)
                    if frame is not None:
                        bits_per_sample = getattr(frame.format, "bits", None)
                except Exception:
                    bits_per_sample = None

            # 采样帧数
            frames: int | None = None
            if total_samples is not None:
                frames = total_samples
            elif lossless and sample_rate > 0 and duration > 0:
                frames = round(duration * sample_rate)

            channels = getattr(codec_context, "channels", None)
            if channels is None:
                layout = getattr(codec_context, "layout", None)
                channels = getattr(layout, "nb_channels", 0)

            return AudioInfo(
                format=suffix.lstrip(".") or (container.format.name or "unknown"),
                duration_sec=max(float(duration), 0.0),
                sample_rate=sample_rate,
                channels=int(channels or 0),
                codec=str(codec_context.name or "unknown"),
                bits_per_sample=bits_per_sample,
                frames=frames,
            )
    except AudioProbeError:
        raise
    except Exception as exc:
        raise AudioProbeError(f"无法读取音频: {exc}") from exc


class AudioDecodeError(PyAvError):
    """音频解码失败"""


def _decode(
    path: str | Path,
    layout: str | None = None,
    rate: int | None = None,
) -> tuple[np.ndarray, int]:
    """用 PyAV 解码成 float32, 返回 (声道, 采样) 和采样率"""
    audio_path = Path(path).expanduser()

    av = _ensure_available()

    try:
        with av.open(str(audio_path)) as container:
            stream = next((item for item in container.streams if item.type == "audio"), None)
            if stream is None:
                raise AudioDecodeError("文件中无音频流")

            sample_rate = int(stream.codec_context.sample_rate or 0)
            if sample_rate <= 0:
                raise AudioDecodeError("音频采样率无效")
            if rate is None:
                rate = sample_rate
            if layout is None:
                native = stream.codec_context.layout
                layout = native.name if native is not None else None
                if not layout:
                    channels = getattr(stream.codec_context, "channels", 0) or 0
                    layout = "mono" if channels == 1 else "stereo"

            resampler = av.AudioResampler(format="fltp", layout=layout, rate=rate)
            chunks = []
            for frame in container.decode(audio=0):
                for output in resampler.resample(frame):
                    chunks.append(output.to_ndarray())
            for output in resampler.resample(None):
                chunks.append(output.to_ndarray())
    except AudioDecodeError:
        raise
    except Exception as exc:
        raise AudioDecodeError(f"无法解码音频: {exc}") from exc

    if not chunks:
        raise AudioDecodeError("未解码出音频数据")

    # 0是声道, 1是时间, 按时间顺序排序数据块
    data = np.concatenate(chunks, axis=1)
    return np.asarray(data, dtype=np.float32), rate


def decode_mono(path: str | Path, sample_rate: int = 22050) -> np.ndarray:
    """用 PyAV 把音频解码成单声道 float32, 并重采样到指定采样率"""
    data, _ = _decode(path, layout="mono", rate=sample_rate)
    # 如果是多声道音频，只取第一声道
    mono = data[0] if data.ndim == 2 else data
    return np.asarray(mono, dtype=np.float32)


def decode_audio(path: str | Path) -> tuple[np.ndarray, int]:
    """用 PyAV 解码成原始采样率、原始声道的 float32, 返回 (采样, 声道)"""
    data, sample_rate = _decode(path)
    return np.asarray(data.T, dtype=np.float32), sample_rate
