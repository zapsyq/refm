"""和弦 MIDI 量化"""

from __future__ import annotations

from pathlib import Path

from refm.application.errors import AnalysisError
from refm.engines.midi_chords import ChordError
from refm.engines.midi_chords import analyze as analyze_midi
from refm.engines.midi_chords import write_chords_midi


def _song_id(path: Path) -> str:
    """从 MIDI 路径推断歌曲 ID"""
    parent = path.parent.name
    if parent.startswith("song_"):
        return parent
    return path.stem


def analyze_chords(
    midi_path: str | Path,
    workspace: Path,
    bpm: float | None = None,
) -> Path:
    """从 MIDI 量化出和弦 MIDI"""
    path = Path(midi_path).expanduser()
    if not path.is_file():
        raise AnalysisError(f"文件不存在: {path}")
    if bpm is not None and not 20 <= bpm <= 400:
        raise AnalysisError("BPM 必须在 20 到 400 之间")

    song_id = _song_id(path)
    output_path = workspace / "midi" / song_id / "chords.mid"

    try:
        result = analyze_midi(path, bpm=bpm)
        write_chords_midi(result, output_path)
    except (ChordError, OSError) as exc:
        raise AnalysisError(str(exc)) from exc

    return output_path
