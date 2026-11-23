"""歌曲段落模型"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    """一个歌曲段落"""

    start: float
    end: float
    label: str


@dataclass(frozen=True)
class StructureResult:
    """歌曲段落分析结果"""

    model: str
    bpm: float
    sections: list[Section]
