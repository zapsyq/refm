"""把杂乱的 MIDI 量化成和弦长音"""

from __future__ import annotations

import math
import warnings
from pathlib import Path

from refm.domain.chords import ChordEvent, ChordResult

MODEL = "midi-chords"
UNIT_BEATS = 4


class ChordError(Exception):
    """和弦提取失败"""


def _ensure_available():
    """确认 pretty_midi 可用"""
    try:
        import pretty_midi
    except ImportError as exc:
        raise ChordError("缺少 pretty_midi 库") from exc
    return pretty_midi


def _load_notes(path: Path) -> tuple[list[tuple[float, float, int]], float, float]:
    """读取 MIDI 中的音符、BPM 和结束时间"""
    pretty_midi = _ensure_available()

    try:
        # 部分转谱工具会把 tempo 事件写在非零轨道, 读取时会触发警告
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message="Tempo, Key or Time signature change events",
            )
            midi = pretty_midi.PrettyMIDI(str(path))
    except Exception as exc:
        raise ChordError(f"读取 MIDI 失败: {exc}") from exc

    notes: list[tuple[float, float, int]] = []
    for instrument in midi.instruments:
        if instrument.is_drum:
            continue
        for note in instrument.notes:
            if note.end > note.start:
                notes.append((float(note.start), float(note.end), int(note.pitch)))

    if not notes:
        raise ChordError("MIDI 中没有音符")

    _, tempos = midi.get_tempo_changes()
    tempo = float(tempos[0]) if len(tempos) else 120.0
    # midi中时间最晚的音符作为结尾
    end = max(note[1] for note in notes)
    return notes, tempo, end


def _window_presence(
    notes: list[tuple[float, float, int]],
    start: float,
    end: float,
    beats: int,
) -> tuple[list[float], dict[int, int]]:
    """统计窗口内每个音级出现在多少拍里"""
    # 定义一个拍长
    slot = (end - start) / beats
    # 统计每个音级出现的拍索引
    slots = [set() for _ in range(12)]
    # 记录窗口内每个音级的最低八度
    lowest: dict[int, int] = {}

    for note_start, note_end, pitch in notes:
        if note_end <= start or note_start >= end:
            continue

        pitch_class = pitch % 12
        if pitch_class not in lowest or pitch < lowest[pitch_class]:
            lowest[pitch_class] = pitch

        # 窗口内第一个音符的拍索引
        first = max(0, int((note_start - start) / slot))
        # 窗口内最后一个音符的拍索引, ceil 向上取整再减一, 防止音符卡下一拍
        last = min(beats - 1, math.ceil((note_end - start) / slot) - 1)
        for index in range(first, last + 1):
            slots[pitch_class].add(index)

    # 计算每个音级在拍中的出现占比
    presence = [len(slots[pitch_class]) / beats for pitch_class in range(12)]
    return presence, lowest


def _chord_from_presence(
    presence: list[float],
    lowest: dict[int, int],
    threshold: float,
) -> list[int] | None:
    """从音级 presence 中提取一个和弦"""
    kept = [
        pitch_class
        for pitch_class in range(12)
        if presence[pitch_class] >= threshold
    ]

    # 兜底保留两个音级作为和弦
    if len(kept) < 2:
        ranked = sorted(range(12), key=lambda value: presence[value], reverse=True)
        kept = [pitch_class for pitch_class in ranked[:2] if presence[pitch_class] > 0]

    # 单音符无法组成和弦
    if len(kept) < 2:
        return None

    # 超过六个音级时只取置信度最高的两个音级作为和弦
    if len(kept) > 6:
        kept = sorted(kept, key=lambda value: presence[value], reverse=True)[:6]
        kept.sort()

    # 重新排序
    return sorted(lowest[pitch_class] for pitch_class in kept)


def _cosine(left: list[float], right: list[float]) -> float:
    """计算两个音级向量的相似度"""
    # 计算两个向量的点积和模
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


def _unit_vectors(
    notes: list[tuple[float, float, int]],
    bpm: float,
    end: float,
    unit_beats: int,
) -> tuple[list[list[float]], float, int]:
    """按分析单元统计音级"""
    # 分析单元长度
    unit = (60.0 / bpm) * unit_beats
    # 总共要切取多少个单元
    total = max(1, int(math.ceil(end / unit)))
    vectors: list[list[float]] = []

    for index in range(total):
        # 单元开始与结束时间
        start = index * unit
        stop = min(start + unit, end)
        presence, _ = _window_presence(notes, start, stop, unit_beats)
        vectors.append(presence)

    return vectors, unit, total


def _chord_block(
    notes: list[tuple[float, float, int]],
    start: float,
    end: float,
    pitches: list[int],
    beat: float,
) -> tuple[float, float, list[int]] | None:
    """用这一段实际出现的和弦音, 组成一个柱式和弦块"""
    pitch_classes = {pitch % 12 for pitch in pitches}
    relevant = [
        (note_start, note_end, pitch)
        for note_start, note_end, pitch in notes
        if pitch % 12 in pitch_classes
        and note_end > start
        and note_start < end
    ]
    if not relevant:
        return None

    # 和弦块开始时间
    chord_start = max(start, min(note_start for note_start, _, _ in relevant))
    # 只保留在和弦块开始时附近出现的音级
    deadline = chord_start + beat
    kept_classes = {
        pitch % 12
        for note_start, _, pitch in relevant
        if note_start <= deadline
    }
    # 兜底
    if len(kept_classes) < 2:
        kept_classes = pitch_classes

    # 只留下在kept_classes音级中的音符
    kept = [
        (note_start, note_end, pitch)
        for note_start, note_end, pitch in relevant
        if pitch % 12 in kept_classes
    ]
    if not kept:
        return None

    chord_end = min(end, max(note_end for _, note_end, _ in kept))
    if chord_end <= chord_start:
        return None

    block_pitches: list[int] = []
    for pitch_class in kept_classes:
        # 截止时间前的音符
        early = [
            pitch
            for note_start, _, pitch in kept
            if pitch % 12 == pitch_class and note_start <= deadline
        ]
        # 兜底
        if not early:
            early = [
                pitch for _, _, pitch in kept if pitch % 12 == pitch_class
            ]
        # 取最低音级
        block_pitches.append(min(early))

    return round(chord_start, 3), round(chord_end, 3), sorted(block_pitches)


def _analyze_segments(
    notes: list[tuple[float, float, int]],
    bpm: float,
    end: float,
    threshold: float,
) -> list[ChordEvent]:
    """按音级变化切出和弦段, 每段长度由 MIDI 自己决定"""
    unit_beats = UNIT_BEATS
    vectors, unit, total = _unit_vectors(notes, bpm, end, unit_beats)

    # 分界点
    boundaries = [0]
    for index in range(1, total):
        if _cosine(vectors[index - 1], vectors[index]) < 0.9:
            boundaries.append(index)
    boundaries.append(total)

    events: list[ChordEvent] = []
    # 边界配对
    for left, right in zip(boundaries, boundaries[1:]):
        if right <= left:
            continue

        start = left * unit
        stop = min(right * unit, end)
        if stop <= start:
            continue

        # 和弦块拍数
        beats = max(1, (right - left) * unit_beats)
        presence, lowest = _window_presence(notes, start, stop, beats)
        pitches = _chord_from_presence(presence, lowest, threshold)
        if pitches is None:
            continue

        block = _chord_block(notes, start, stop, pitches, 60.0 / bpm)
        if block is None:
            continue

        chord_start, chord_end, block_pitches = block
        events.append(
            ChordEvent(start=chord_start, end=chord_end, pitches=block_pitches)
        )

    return events


def analyze(
    path: str | Path,
    bpm: float | None = None,
    threshold: float = 0.5,
) -> ChordResult:
    """从 MIDI 提取和弦长音"""
    _ensure_available()

    midi_path = Path(path).expanduser()
    notes, tempo, end = _load_notes(midi_path)
    actual_bpm = float(bpm) if bpm is not None else tempo
    if actual_bpm <= 0:
        raise ChordError("BPM 无效")

    events = _analyze_segments(notes, actual_bpm, end, threshold)
    if not events:
        raise ChordError("未检测到和弦")

    return ChordResult(model=MODEL, bpm=round(actual_bpm, 2), chords=events)


def write_chords_midi(result: ChordResult, output_path: str | Path) -> None:
    """把量化后的和弦写成 MIDI"""
    pretty_midi = _ensure_available()

    if not result.chords:
        raise ChordError("没有可写入的和弦")

    midi = pretty_midi.PrettyMIDI(initial_tempo=result.bpm)
    instrument = pretty_midi.Instrument(program=0, name="Chords")

    for event in result.chords:
        for pitch in event.pitches:
            instrument.notes.append(
                pretty_midi.Note(
                    velocity=100,
                    pitch=pitch,
                    start=event.start,
                    end=event.end,
                )
            )

    midi.instruments.append(instrument)

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        midi.write(str(path))
    except Exception as exc:
        raise ChordError(f"写入和弦 MIDI 失败: {exc}") from exc
