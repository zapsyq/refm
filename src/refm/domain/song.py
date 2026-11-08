"""歌曲信息模型"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SongRecord:
    """歌曲指纹及基础元数据"""

    song_id: str
    path: str
    format: str
    sha256: str
    size_bytes: int
    duration_sec: float
    sample_rate: int
    channels: int
    bits_per_sample: int | None
    frames: int | None
