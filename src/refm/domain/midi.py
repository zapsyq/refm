"""MIDI 转谱结果模型"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MidiResult:
    """MIDI 转谱结果"""

    model: str
    midi_path: str
    note_count: int
