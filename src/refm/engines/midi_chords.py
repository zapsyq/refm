"""把杂乱的 MIDI 量化成和弦长音"""

from __future__ import annotations

import math
import warnings
from pathlib import Path

import numpy as np

from refm.domain.chords import ChordEvent, ChordResult

MODEL = "midi-chords"
# 初始分析单元(拍), 越细越能抓住短和弦, 也越容易受旋律干扰
UNIT_BEATS = 2
# 时间×音高密度矩阵的粒度(拍)
FRAME_BEATS = 0.25
# 多尺度平滑的宽度(拍), 相当于把钢琴窗从近到远缩小
SMOOTH_BEATS = (1.0, 2.0, 4.0)
# 一个音级在拍槽里至少覆盖这个比例, 才算这一拍出现过
SLOT_RATIO = 0.25
# 一个音级要在块内至少一半的拍里出现, 才算和弦音
TONE_RATIO = 0.5
# 相邻块合并所需的最低音级集合相似度
MERGE_RATIO = 0.5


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


def _density_matrix(
    notes: list[tuple[float, float, int]],
    bpm: float,
    end: float,
) -> tuple[np.ndarray, float]:
    """把音符铺成全曲的时间×音高密度矩阵"""
    frame = 60.0 / bpm * FRAME_BEATS
    total = max(1, int(math.ceil(end / frame)))
    matrix = np.zeros((total, 12), dtype=float)

    for note_start, note_end, pitch in notes:
        first = max(0, int(note_start / frame))
        last = min(total, int(math.ceil(note_end / frame)))
        if last <= first:
            last = min(total, first + 1)
        matrix[first:last, pitch % 12] += 1.0

    return matrix, frame


def _smooth(matrix: np.ndarray, sigma: float) -> np.ndarray:
    """沿时间轴做高斯平滑, sigma 越大越接近缩小钢琴窗"""
    radius = max(1, int(round(sigma * 3)))
    radius = min(radius, matrix.shape[0] - 1)
    offsets = np.arange(-radius, radius + 1, dtype=float)
    kernel = np.exp(-0.5 * (offsets / sigma) ** 2)
    kernel /= kernel.sum()

    padded = np.pad(matrix, ((radius, radius), (0, 0)))
    smoothed = np.zeros_like(matrix)
    for index in range(matrix.shape[1]):
        smoothed[:, index] = np.convolve(padded[:, index], kernel, mode="valid")
    return smoothed


def _macro_views(matrix: np.ndarray, beat_frames: float) -> list[np.ndarray]:
    """生成多尺度平滑后的音高密度视图"""
    return [_smooth(matrix, scale * beat_frames) for scale in SMOOTH_BEATS]


def _cosine(left: list[float], right: list[float]) -> float:
    """计算两个音级向量的相似度"""
    # 计算两个向量的点积和模
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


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
    # 每个拍槽里音级实际覆盖的时长, 用来过滤一闪而过的音符
    covered = [[0.0] * beats for _ in range(12)]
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
            slot_start = start + index * slot
            slot_stop = slot_start + slot
            overlap = min(note_end, slot_stop) - max(note_start, slot_start)
            if overlap > 0:
                covered[pitch_class][index] += overlap

    for pitch_class in range(12):
        for index in range(beats):
            if covered[pitch_class][index] >= slot * SLOT_RATIO:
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


def _block_state(
    notes: list[tuple[float, float, int]],
    start: float,
    stop: float,
    beat: float,
) -> tuple[frozenset[int], int | None]:
    """取一个时间块的和弦音级与低音音级"""
    beats = max(1, int(round((stop - start) / beat)))
    presence, lowest = _window_presence(notes, start, stop, beats)
    pitches = _chord_from_presence(presence, lowest, TONE_RATIO)
    if pitches is None:
        return frozenset(), None
    return frozenset(pitch % 12 for pitch in pitches), pitches[0] % 12


def _macro_vector(
    views: list[np.ndarray],
    frame: float,
    start: float,
    stop: float,
) -> list[float]:
    """块内多尺度平滑后的音高分布, 用来比较两个块的宏观相似度"""
    lo = max(0, int(start / frame))
    hi = min(views[0].shape[0], int(math.ceil(stop / frame)))
    if hi <= lo:
        return [0.0] * 12

    result = [0.0] * 12
    for view in views:
        block = view[lo:hi].mean(axis=0)
        total = float(block.sum())
        if total <= 0:
            continue
        for index in range(12):
            result[index] += float(block[index]) / total

    return [value / len(views) for value in result]


def _can_merge(
    left: frozenset[int],
    right: frozenset[int],
    left_bass: int | None,
    right_bass: int | None,
):
    """判断相邻两块是否还属于同一个和弦"""
    if not left or not right:
        return False
    if left == right:
        return True
    if left_bass != right_bass:
        return False

    union = left | right
    overlap = len(left & right) / len(union)
    return left <= right or right <= left or overlap >= MERGE_RATIO


def _block_pitches(
    notes: list[tuple[float, float, int]],
    start: float,
    stop: float,
    classes: frozenset[int],
) -> list[int]:
    """按实际重叠时长给每个音级挑一个音高"""
    result: list[int] = []

    for pitch_class in classes:
        overlap: dict[int, float] = {}
        for note_start, note_end, pitch in notes:
            if pitch % 12 != pitch_class:
                continue
            begin = max(note_start, start)
            finish = min(note_end, stop)
            if finish <= begin:
                continue
            overlap[pitch] = overlap.get(pitch, 0.0) + (finish - begin)

        if not overlap:
            continue

        # 只保留实际重叠接近最长的那几个八度, 再取最低音
        best = max(overlap.values())
        candidates = [
            pitch for pitch, value in overlap.items() if value >= best * 0.5
        ]
        result.append(min(candidates))

    return sorted(set(result))


def _analyze_segments(
    notes: list[tuple[float, float, int]],
    bpm: float,
    end: float,
) -> list[ChordEvent]:
    """按音级集合的变化切出和弦段, 每段长度由 MIDI 自己决定"""
    beat = 60.0 / bpm
    matrix, frame = _density_matrix(notes, bpm, end)
    views = _macro_views(matrix, 1.0 / FRAME_BEATS)

    # 先按最细的单元切分
    step = beat * UNIT_BEATS
    total = max(1, int(math.ceil(end / step)))
    blocks: list[list] = []
    for index in range(total):
        start = index * step
        stop = min(start + step, end)
        if stop <= start:
            continue
        classes, bass = _block_state(notes, start, stop, beat)
        blocks.append(
            [start, stop, classes, bass, _macro_vector(views, frame, start, stop)]
        )

    # 贪心合并: 宏观音高分布越接近的相邻块越先合并
    while True:
        best = -1
        best_score = -1.0
        for index in range(len(blocks) - 1):
            left, right = blocks[index], blocks[index + 1]
            if not _can_merge(left[2], right[2], left[3], right[3]):
                continue
            score = _cosine(left[4], right[4])
            if score > best_score:
                best_score = score
                best = index
        if best < 0:
            break

        left, right = blocks[best], blocks[best + 1]
        start, stop = left[0], right[1]
        classes, bass = _block_state(notes, start, stop, beat)
        blocks[best] = [
            start,
            stop,
            classes,
            bass,
            _macro_vector(views, frame, start, stop),
        ]
        del blocks[best + 1]

    events: list[ChordEvent] = []
    for start, stop, classes, _, _ in blocks:
        if not classes:
            continue
        pitches = _block_pitches(notes, start, stop, classes)
        if not pitches:
            continue
        start = round(start, 3)
        stop = round(stop, 3)
        if (
            events
            and events[-1].pitches == pitches
            and events[-1].end >= start - 1e-6
        ):
            previous = events[-1]
            events[-1] = ChordEvent(
                start=previous.start,
                end=stop,
                pitches=pitches,
            )
        else:
            events.append(ChordEvent(start=start, end=stop, pitches=pitches))

    return events


def analyze(path: str | Path, bpm: float | None = None) -> ChordResult:
    """从 MIDI 提取和弦长音"""
    _ensure_available()

    midi_path = Path(path).expanduser()
    notes, tempo, end = _load_notes(midi_path)
    actual_bpm = float(bpm) if bpm is not None else tempo
    if actual_bpm <= 0:
        raise ChordError("BPM 无效")

    events = _analyze_segments(notes, actual_bpm, end)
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
