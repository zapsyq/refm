"""歌曲信息模型"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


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

    def to_dict(self) -> dict[str, Any]:
        """将歌曲元数据对象转换为字典。"""
        return asdict(self)
