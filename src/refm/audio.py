"""基于 PyAV 的音频探测"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


class AudioProbeError(Exception):
    """音频探测失败"""


@dataclass(frozen=True)
class AudioInfo:
    """音频流基础信息"""

    format: str
    duration_sec: float
    sample_rate: int
    channels: int
    codec: str
    bits_per_sample: int | None
    frames: int | None


def probe_audio(path: str | Path) -> AudioInfo:
    """用 PyAV 读取容器和第一条音频流的元数据"""
    audio_path = Path(path).expanduser()

    try:
        import av
    except ImportError as exc:
        raise AudioProbeError("缺少 PyAV 库") from exc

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

            bits_per_sample: int | None = None
            total_samples: int | None = None

            if duration <= 0:
                # 有些容器头部没有总时长，只能解码计数
                first_format = None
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
