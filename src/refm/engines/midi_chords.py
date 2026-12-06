"""把杂乱的 MIDI 量化成和弦长音"""

from __future__ import annotations

import math
import warnings
from pathlib import Path
from typing import NamedTuple

import numpy as np

from refm.domain.chords import ChordEvent, ChordResult

MODEL = "midi-chords"
# 初始分析单元(拍), 越细越能捕获短和弦, 也越容易受旋律干扰
UNIT_BEATS = 2
# 时间×音高密度矩阵的粒度(拍/帧)
FRAME_BEATS = 0.25
# 多尺度平滑的宽度(拍), 相当于把钢琴窗从近到远缩小
SMOOTH_BEATS = (1.0, 2.0, 4.0)
# 音级时长阈值, 当音级时长超过该阈值才视为存在该音级
SLOT_RATIO = 0.25
# 音级占比阈值, 当音级占比超过该阈值才视为和弦和弦音
TONE_RATIO = 0.5
# 相邻块合并所需的最少音级集合相似度阈值
MERGE_RATIO = 0.5
# 每个音级最多保留的八度数
MAX_OCTAVES = 2
# 八度时长阈值，达到音级内最长八度的n比例才入选
BASE_OCTAVE_RATIO = 0.5
# 额外八度的时长阈值
EXTRA_OCTAVE_RATIO = 0.7
# 每个和弦块最多保留的音数
MAX_CHORD_NOTES = 8


class _Block(NamedTuple):
    """一个待合并的时间块"""

    # 时间块开始时间
    start: float
    # 时间块结束时间
    stop: float
    # 时间块中出现的音级集合
    classes: frozenset[int]
    # 时间块中出现的最低音级
    bass: int | None
    # 时间块中从三个尺度观察的12个音级的分布
    macro: list[float]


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
    """把音符铺成全曲的时间×音级密度矩阵"""
    # 秒/帧
    frame = 60.0 / bpm * FRAME_BEATS
    # 时间轴总帧长, 保证非空矩阵, 至少为1帧
    total = max(1, int(math.ceil(end / frame)))
    # 建全0矩阵, 行为帧, 列为音级
    matrix = np.zeros((total, 12), dtype=float)

    for note_start, note_end, pitch in notes:
        # 窗口内第一个音符的帧索引
        first = max(0, int(note_start / frame))
        # 窗口内最后一个音符的帧索引
        last = min(total, int(math.ceil(note_end / frame)))
        if last <= first:
            # 不超过总帧数, 同时至少保留一帧
            last = min(total, first + 1)
        # 音符写入密度矩阵中
        matrix[first:last, pitch % 12] += 1.0

    return matrix, frame


def _smooth(matrix: np.ndarray, sigma: float) -> np.ndarray:
    """沿时间轴做高斯平滑, sigma 越大越接近缩小钢琴窗"""
    # (卷积核大小)平滑看到的最大宽度, 三sigma原则
    radius = max(1, int(round(sigma * 3)))
    # (卷积核大小)平滑的宽度不能超过总帧数
    radius = min(radius, matrix.shape[0] - 1)
    # 每帧相对中心的偏移量
    offsets = np.arange(-radius, radius + 1, dtype=float)
    # 计算高斯权重
    kernel = np.exp(-0.5 * (offsets / sigma) ** 2)
    # 归一化
    kernel /= kernel.sum()

    # 矩阵填充, 防止卷积核超出矩阵边界
    padded = np.pad(matrix, ((radius, radius), (0, 0)))
    # 复制与密度矩阵相同大小的矩阵保存平滑后的结果
    smoothed = np.zeros_like(matrix)
    # 取12音级, 每个音级进行一次平滑卷积
    for index in range(matrix.shape[1]):
        # 卷积后保存结果
        smoothed[:, index] = np.convolve(padded[:, index], kernel, mode="valid")
    return smoothed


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
    # 定义一个拍长(秒/拍)
    slot = (end - start) / beats
    # 创建二维表, 行为拍, 列为音级, 保存音级覆盖时长
    covered = [[0.0] * beats for _ in range(12)]
    # 记录窗口内每个音级的最低八度
    lowest: dict[int, int] = {}

    for note_start, note_end, pitch in notes:
        if note_end <= start or note_start >= end:
            continue

        # 更新最低音
        pitch_class = pitch % 12
        if pitch_class not in lowest or pitch < lowest[pitch_class]:
            lowest[pitch_class] = pitch

        # 音符开始的拍索引
        first = max(0, int((note_start - start) / slot))
        # 音符结束的拍索引, ceil 向上取整再减一, 防止音符卡下一拍
        last = min(beats - 1, math.ceil((note_end - start) / slot) - 1)
        for index in range(first, last + 1):
            # 音符开始时间
            slot_start = start + index * slot
            # 音符结束时间
            slot_stop = slot_start + slot
            overlap = min(note_end, slot_stop) - max(note_start, slot_start)
            if overlap > 0:
                covered[pitch_class][index] += overlap

    # 计算每个音级在拍中的出现占比
    presence = [
        sum(1 for value in covered[pitch_class] if value >= slot * SLOT_RATIO)
        / beats
        for pitch_class in range(12)
    ]
    return presence, lowest


def _chord_from_presence(
    presence: list[float],
    threshold: float,
) -> list[int]:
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
        return []

    # 超过六个音级时只取其中置信度最高的六个音级作为和弦
    if len(kept) > 6:
        kept = sorted(kept, key=lambda value: presence[value], reverse=True)[:6]

    # 重新排序
    return sorted(kept)


def _block_state(
    notes: list[tuple[float, float, int]],
    start: float,
    stop: float,
    beat: float,
) -> tuple[frozenset[int], int | None]:
    """取一个时间块的和弦音级与低音音级"""
    beats = max(1, int(round((stop - start) / beat)))
    presence, lowest = _window_presence(notes, start, stop, beats)
    kept = _chord_from_presence(presence, TONE_RATIO)
    if not kept:
        return frozenset(), None

    # 将候选音级传入lowest中, 获取每个候选音级最低的音高, min取音高最低的音级作为bass
    bass = min(kept, key=lambda pitch_class: lowest[pitch_class])
    return frozenset(kept), bass


def _macro_vector(
    views: list[np.ndarray],
    frame: float,
    start: float,
    stop: float,
) -> list[float]:
    """块内多尺度平滑后的音高分布, 用来比较两个块的宏观相似度"""
    # 块开始时间换算成帧索引
    lo = max(0, int(start / frame))
    # 块结束时间换算成帧索引，且不能超出矩阵总帧数
    hi = min(views[0].shape[0], int(math.ceil(stop / frame)))
    if hi <= lo:
        # 返回全零向量避免出错
        return [0.0] * 12

    # 存储三个尺度各自归一化后的 12 维音高分布矩阵, 用于最后取平均 
    vectors = []
    # 遍历每个尺度的分布矩阵
    for view in views:
        # 将块内的音高按帧进行平均, 将多帧压缩为一个12维的向量
        block = view[lo:hi].mean(axis=0)
        # 求和, 后面做归一化
        total = float(block.sum())
        if total > 0:
            # 归一化后加入列表
            vectors.append(block / total)
    if not vectors:
        return [0.0] * 12

    # 三个尺度的向量再取平均
    return np.mean(vectors, axis=0).tolist()


def _can_merge(
    left: frozenset[int],
    right: frozenset[int],
    left_bass: int | None,
    right_bass: int | None,
):
    """判断相邻两块是否还属于同一个和弦"""
    # 有空段, 不合并和弦
    if not left or not right:
        return False
    # 左右完全相等, 合并
    if left == right:
        return True
    # 根音不同, 不合并
    if left_bass != right_bass:
        return False

    # 为互相的子集, 合并
    if left <= right or right <= left:
        return True
    # 交集/并集为重合部分, 重合部分大于阈值才允许合并
    return len(left & right) / len(left | right) >= MERGE_RATIO


def _union_length(spans: list[tuple[float, float]]) -> float:
    """对每个音高使用, 合并音符重叠区间, 返回总时长"""
    spans.sort()
    total = 0.0
    # 以当前音符为起点, 遍历所有音符, 大于则替换
    start, end = spans[0]
    for left, right in spans[1:]:
        if left <= end:
            end = max(end, right)
            continue
        total += end - start
        start, end = left, right
    return total + end - start


def _block_pitches(
    notes: list[tuple[float, float, int]],
    start: float,
    stop: float,
    classes: frozenset[int],
) -> list[int]:
    """合并重叠区间算出每个八度的真实时长, 据此为各音级挑选八度音高"""
    # 音级、音高、时间块
    spans: dict[int, dict[int, list[tuple[float, float]]]] = {}
    for note_start, note_end, pitch in notes:
        pitch_class = pitch % 12
        if pitch_class not in classes:
            continue
        begin = max(note_start, start)
        finish = min(note_end, stop)
        if finish <= begin:
            continue
        # 拿到spans的外层值, 没有就以该音级为键新建一个空字典为值
        spans.setdefault(pitch_class, {}).setdefault(pitch, []).append(
            (begin, finish)
        )

    # 每个音级选最低的若干个达标八度
    selected: dict[int, float] = {}
    for pitch_class in classes:
        values = spans.get(pitch_class)
        if not values:
            continue
        # 同一个音高的重复音符先并集, 避免重复音把时长抬高
        merged = {
            pitch: _union_length(intervals)
            for pitch, intervals in values.items()
        }
        best = max(merged.values())
        base_candidates = sorted(
            pitch
            for pitch, value in merged.items()
            if value >= best * BASE_OCTAVE_RATIO
        )
        if not base_candidates:
            continue
        # 取最低八度并记录信息
        base = base_candidates[0]
        selected[base] = merged[base]
        # 额外八度要求的阈值
        extra_candidates = [
            pitch
            for pitch in sorted(merged)
            if pitch > base and merged[pitch] >= best * EXTRA_OCTAVE_RATIO
        ]
        for pitch in extra_candidates[:MAX_OCTAVES - 1]:
            selected[pitch] = merged[pitch]

    # 超过总音数上限时, 保留最低音, 其余取时长最长的
    if len(selected) > MAX_CHORD_NOTES:
        lowest = min(selected)
        rest = sorted(
            (pitch for pitch in selected if pitch != lowest),
            key=lambda pitch: (-selected[pitch], pitch),
        )
        keep = {lowest, *rest[:MAX_CHORD_NOTES - 1]}
        selected = {
            pitch: value
            for pitch, value in selected.items()
            if pitch in keep
        }

    return sorted(selected)


def _analyze_segments(
    notes: list[tuple[float, float, int]],
    bpm: float,
    end: float,
) -> list[ChordEvent]:
    """按音级集合的变化切出和弦段, 每段长度由 MIDI 自己决定"""
    # 秒/拍
    beat = 60.0 / bpm
    # 密度矩阵生成
    matrix, frame = _density_matrix(notes, bpm, end)
    # 多尺度平滑: 从近到远缩小钢琴窗
    views = [_smooth(matrix, scale / FRAME_BEATS) for scale in SMOOTH_BEATS]

    # 按定义的单元大小切分
    step = beat * UNIT_BEATS
    # 切分后的总块数
    total = max(1, int(math.ceil(end / step)))
    blocks: list[_Block] = []
    for index in range(total):
        start = index * step
        stop = min(start + step, end)
        if stop <= start:
            continue
        classes, bass = _block_state(notes, start, stop, beat)
        blocks.append(
            _Block(
                start,
                stop,
                classes,
                bass,
                _macro_vector(views, frame, start, stop),
            )
        )

    # 贪心合并: 宏观音高分布越接近的相邻块越先合并
    while True:
        best = -1
        best_score = -1.0
        for index in range(len(blocks) - 1):
            left, right = blocks[index], blocks[index + 1]
            if not _can_merge(left.classes, right.classes, left.bass, right.bass):
                continue
            score = _cosine(left.macro, right.macro)
            if score > best_score:
                best_score = score
                best = index
        if best < 0:
            break

        left, right = blocks[best], blocks[best + 1]
        start, stop = left.start, right.stop
        classes, bass = _block_state(notes, start, stop, beat)
        blocks[best] = _Block(
            start, stop, classes, bass, _macro_vector(views, frame, start, stop)
        )
        del blocks[best + 1]

    events: list[ChordEvent] = []
    for block in blocks:
        if not block.classes:
            continue
        pitches = _block_pitches(notes, block.start, block.stop, block.classes)
        if not pitches:
            continue
        start = round(block.start, 3)
        stop = round(block.stop, 3)
        # 如果存在和弦块, 切和弦内音相同, 并且和弦块无中断, 则合并, 以最开始的和弦块为开始时间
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
            # 否则创建新和弦块
        else:
            events.append(ChordEvent(start=start, end=stop, pitches=pitches))

    return events


def analyze(path: str | Path, bpm: float | None = None) -> ChordResult:
    """从 MIDI 提取和弦长音"""
    midi_path = Path(path).expanduser()
    notes, tempo, end = _load_notes(midi_path)
    actual_bpm = float(bpm) if bpm is not None else tempo
    if actual_bpm <= 0:
        raise ChordError("BPM 无效")

    events = _analyze_segments(notes, actual_bpm, end)
    if not events:
        raise ChordError("未检测到和弦")

    return ChordResult(model=MODEL, bpm=round(actual_bpm), chords=events)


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
