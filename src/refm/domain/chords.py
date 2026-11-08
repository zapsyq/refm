"""和弦 MIDI 结果模型"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ChordEvent:
    """一个和弦块"""

    start: float
    end: float
    pitches: list[int]


@dataclass(frozen=True)
class ChordResult:
    """和弦 MIDI 结果"""

    model: str
    bpm: float
    chords: list[ChordEvent]
