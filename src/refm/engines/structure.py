"""基于 librosa 的歌曲段落分析"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from refm.domain.structure import Section, StructureResult
from refm.engines.pyav import PyAvError, decode_mono

MODEL = "librosa-structure"

# 解码采样率
SAMPLE_RATE = 22050
# 采样长度
N_FFT = 2048
# 步长
HOP_LENGTH = 512
# MFCC 音色特征维数
N_MFCC = 20
# 卷积核观察尺度(例: 前后8拍)
KERNEL_BEATS = (8, 16, 32)
# 一个段落最少要几拍
MIN_SECTION_BEATS = 16
# 段落变化分数曲线阈值控制参数, n倍标准差
PEAK_SIGMA = 0.5
# 段落聚类相似度
CLUSTER_SIMILARITY = 0.5
# 能量相对最高能量段的比例, 达到该比例可被认定为副歌
CHORUS_RATIO = 0.8

# 和声在自相似矩阵中的权重, 剩余权重为音色
CHROMA_WEIGHT = 0.6
MFCC_WEIGHT = 1.0 - CHROMA_WEIGHT

# 各分轨在段落变化投票里的权重
STEM_WEIGHTS = {
    "drums": 0.4,
    "vocals": 0.3,
    "other": 0.2,
    "bass": 0.1,
}
# 分轨名称
STEM_NAMES = tuple(STEM_WEIGHTS)

# 分轨在最终结果里的权重, 剩余权重给全曲
STEM_WEIGHT = 0.9
MIX_WEIGHT = 1.0 - STEM_WEIGHT


class StructureError(Exception):
    """段落分析失败"""


def _ensure_available():
    """确认 librosa 可用"""
    try:
        import librosa
    except ImportError as exc:
        raise StructureError("缺少 librosa 库") from exc
    return librosa


def _load_audio(path: Path) -> np.ndarray:
    """解码单声道音频"""
    try:
        audio = decode_mono(path, SAMPLE_RATE)
    except PyAvError as exc:
        raise StructureError(str(exc)) from exc

    if audio.size == 0:
        raise StructureError("该音频为空")
    return audio


def _sync_feature(feature: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """按拍对特征取平均"""
    blocks = [
        # 取此拍的平均特征
        feature[:, start:stop].mean(axis=1)
        for start, stop in zip(edges[:-1], edges[1:])
        if stop > start
    ]
    return np.stack(blocks, axis=1)


def _beat_edges(
    audio: np.ndarray,
    beats: list[float],
) -> tuple[np.ndarray, np.ndarray]:
    """拍时间与帧换算"""
    if len(beats) < 4:
        raise StructureError("未检测到足够的拍点")

    librosa = _ensure_available()
    # 总帧长
    frames = 1 + len(audio) // HOP_LENGTH
    # 拍时间换算为帧
    beat_frames = librosa.time_to_frames(
        beats,
        sr=SAMPLE_RATE,
        hop_length=HOP_LENGTH,
    )

    # 每一拍从第几帧开始
    edges = [0]
    # 每一拍从第几秒开始
    times = [0.0]
    for beat, frame in zip(beats, beat_frames):
        # 防止帧数越界
        index = int(min(max(int(frame), 0), frames))
        if index > edges[-1]:
            edges.append(index)
            times.append(float(beat))

    # 补结尾
    duration = len(audio) / SAMPLE_RATE
    if frames > edges[-1]:
        edges.append(frames)
        times.append(duration)
    else:
        times[-1] = duration

    if len(edges) < 2:
        raise StructureError("未检测到足够的拍点")

    return np.asarray(edges, dtype=int), np.asarray(times, dtype=float)


def _beat_features(
    audio: np.ndarray,
    edges: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """提取按拍聚合的和声与音色特征"""
    librosa = _ensure_available()
    chroma = librosa.feature.chroma_cens(
        y=audio,
        sr=SAMPLE_RATE,
        hop_length=HOP_LENGTH,
    )
    mfcc = librosa.feature.mfcc(
        y=audio,
        sr=SAMPLE_RATE,
        n_mfcc=N_MFCC,
        n_fft=N_FFT,
        hop_length=HOP_LENGTH,
    )
    return _sync_feature(chroma, edges), _sync_feature(mfcc, edges)


def _beat_rms(audio: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """提取按拍聚合的能量"""
    librosa = _ensure_available()
    rms = librosa.feature.rms(
        y=audio,
        frame_length=N_FFT,
        hop_length=HOP_LENGTH,
    )[0]
    return _sync_feature(rms.reshape(1, -1), edges)[0]


def _normalize(matrix: np.ndarray) -> np.ndarray:
    """对每拍特征做归一化"""
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.maximum(norms, 1e-8)


def _standardize(matrix: np.ndarray) -> np.ndarray:
    """对每条特征做标准化"""
    mean = matrix.mean(axis=0, keepdims=True)
    std = matrix.std(axis=0, keepdims=True)
    return (matrix - mean) / np.maximum(std, 1e-8)


def _similarity(chroma: np.ndarray, mfcc: np.ndarray) -> np.ndarray:
    """用和声与音色构造自相似矩阵"""
    harmony = _normalize(chroma.T)
    timbre = _normalize(_standardize(mfcc.T))
    # 矩阵x转置即各拍相似度, 权重相乘相加获得自相似矩阵
    return CHROMA_WEIGHT * (harmony @ harmony.T) + MFCC_WEIGHT * (timbre @ timbre.T)


def _checkerboard(half: int) -> np.ndarray:
    """高斯渐变卷积核"""
    offsets = np.arange(-half, half)
    taper = np.exp(-0.5 * (offsets / (half / 2.0)) ** 2)
    kernel = np.outer(taper, taper)
    kernel[:half, :half] *= 1.0
    kernel[half:, half:] *= 1.0
    kernel[:half, half:] *= -1.0
    kernel[half:, :half] *= -1.0
    return kernel


def _novelty(ssm: np.ndarray) -> np.ndarray:
    """多尺度棋盘核的段落变化曲线"""
    total = ssm.shape[0]
    curve = np.zeros(total)

    for half in KERNEL_BEATS:
        size = half * 2
        if total <= size:
            continue
        kernel = _checkerboard(half)
        padded = np.pad(ssm, half, mode="edge")
        local = np.zeros(total)
        for index in range(half, total - half):
            window = padded[index:index + size, index:index + size]
            local[index] = float(np.sum(window * kernel))
        deviation = float(local.std())
        if deviation > 0:
            local = (local - local.mean()) / deviation
        curve += local

    return curve


def _merge_short(boundaries: list[int], novelty: np.ndarray) -> list[int]:
    """合并过短的段落"""
    while len(boundaries) > 2:
        # 边界计算段落长度
        lengths = [
            right - left for left, right in zip(boundaries, boundaries[1:])
        ]
        shortest = min(range(len(lengths)), key=lambda index: lengths[index])
        if lengths[shortest] >= MIN_SECTION_BEATS:
            break

        # 创建一个空列表保存待删除边界
        candidates = []
        # 非第一段, 可以删除
        if shortest > 0:
            candidates.append(shortest)
        # 非最后一段, 可以删除
        if shortest + 1 < len(boundaries) - 1:
            candidates.append(shortest + 1)
        if not candidates:
            break
        # 删除置信度低的边界
        remove = min(candidates, key=lambda index: novelty[boundaries[index]])
        del boundaries[remove]

    return boundaries


def _boundaries(novelty: np.ndarray, total: int) -> list[int]:
    """从 novelty 曲线(段落变化分数曲线)上取段落边界"""
    librosa = _ensure_available()

    delta = float(np.mean(novelty) + PEAK_SIGMA * np.std(novelty))
    # librosa峰值检测工具
    peaks = librosa.util.peak_pick(
        novelty,
        pre_max=4,
        post_max=4,
        pre_avg=4,
        post_avg=4,
        delta=delta,
        wait=MIN_SECTION_BEATS,
    )

    boundaries = [0]
    for peak in peaks:
        # novelty曲线以拍计算, 直接转int作为索引
        index = int(peak)
        if MIN_SECTION_BEATS <= index <= total - MIN_SECTION_BEATS:
            boundaries.append(index)
    # 最后加上总拍数作为结尾
    boundaries.append(total)

    return _merge_short(boundaries, novelty)


def _stem_ssms(
    stems: dict[str, Path],
    edges: np.ndarray,
    length: int,
) -> dict[str, np.ndarray]:
    """逐轨构造自相似矩阵"""
    ssms: dict[str, np.ndarray] = {}

    for name in STEM_NAMES:
        path = stems.get(name)
        if path is None or not Path(path).is_file():
            raise StructureError(f"缺少分轨: {name}")

        audio = _load_audio(Path(path))
        if audio.size > length:
            audio = audio[:length]
        elif audio.size < length:
            audio = np.pad(audio, (0, length - audio.size))

        chroma, mfcc = _beat_features(audio, edges)
        ssms[name] = _similarity(chroma, mfcc)

    return ssms


def _curve(ssm: np.ndarray) -> np.ndarray:
    """novelty 曲线并做 z-score"""
    curve = _novelty(ssm)
    deviation = float(curve.std())
    if deviation > 0:
        curve = (curve - curve.mean()) / deviation
    return curve


def _combined_novelty(
    mix_ssm: np.ndarray,
    ssms: dict[str, np.ndarray],
) -> np.ndarray:
    """全曲和分轨 novelty 归一化后按权重相加"""
    stem = np.zeros(mix_ssm.shape[0])
    for name, ssm in ssms.items():
        stem += STEM_WEIGHTS[name] * _curve(ssm)
    return MIX_WEIGHT * _curve(mix_ssm) + STEM_WEIGHT * stem


def _combined_ssm(
    mix_ssm: np.ndarray,
    ssms: dict[str, np.ndarray],
) -> np.ndarray:
    """全曲和分轨自相似矩阵按权重相加"""
    stem = np.zeros_like(mix_ssm)
    for name, ssm in ssms.items():
        stem += STEM_WEIGHTS[name] * ssm
    return MIX_WEIGHT * mix_ssm + STEM_WEIGHT * stem


def _section_similarity(ssm: np.ndarray, boundaries: list[int]) -> np.ndarray:
    """从拍自相似度矩阵中计算段落的自相似度矩阵"""
    # 段落数
    count = len(boundaries) - 1
    similarity = np.zeros((count, count))

    for left in range(count):
        for right in range(left, count):
            block = ssm[
                boundaries[left]:boundaries[left + 1],
                boundaries[right]:boundaries[right + 1],
            ]
            value = float(block.mean())
            similarity[left, right] = value
            similarity[right, left] = value

    return similarity


def _group_sections(similarity: np.ndarray) -> list[int]:
    """把相似段落聚成同一组"""
    groups: list[list[int]] = []
    labels: list[int] = []

    for index in range(similarity.shape[0]):
        if not groups:
            groups.append([index])
            labels.append(0)
            continue

        scores = [
            float(np.mean([similarity[index, member] for member in group]))
            for group in groups
        ]
        best = int(np.argmax(scores))
        if scores[best] >= CLUSTER_SIMILARITY:
            labels.append(best)
            groups[best].append(index)
        else:
            groups.append([index])
            labels.append(len(groups) - 1)

    return labels


def _section_labels(groups: list[int], energies: np.ndarray) -> list[str]:
    """按重复分组、能量和位置推断段落标签"""
    if len(groups) == 1:
        return ["section"]

    count = len(groups)
    middle = range(1, count - 1) if count > 2 else range(count)
    peak = max(float(energies[index]) for index in middle)
    threshold = peak * CHORUS_RATIO
    chorus_groups = {
        groups[index]
        for index in middle
        if float(energies[index]) >= threshold
    }

    # 桥段是中间只出现一次、且不是副歌的组
    group_size = [0] * (max(groups) + 1)
    for group in groups:
        group_size[group] += 1
    unique_groups = [
        group
        for group in range(len(group_size))
        if group_size[group] == 1
        and group not in chorus_groups
        and groups[0] != group
        and groups[-1] != group
    ]
    bridge_group = unique_groups[0] if len(unique_groups) == 1 else None
    median_energy = float(np.median(energies))
    labels = []

    for index, group in enumerate(groups):
        energy = float(energies[index])

        if index == 0 and energy <= median_energy:
            label = "intro"
        elif index == count - 1 and group not in chorus_groups:
            label = "outro"
        elif group in chorus_groups:
            label = "chorus"
        elif bridge_group is not None and group == bridge_group:
            label = "bridge"
        else:
            label = "verse"

        labels.append(label)

    return labels


def _merge_adjacent(sections: list[Section]) -> list[Section]:
    """合并相邻且标签相同的段落"""
    merged: list[Section] = []

    for section in sections:
        # 与上一段标签相同且首尾相连, 合并成一段
        if (
            merged
            and merged[-1].label == section.label
            and abs(merged[-1].end - section.start) < 1e-6
        ):
            previous = merged[-1]
            merged[-1] = Section(
                start=previous.start,
                end=section.end,
                label=previous.label,
            )
            continue
        merged.append(section)

    return merged


def analyze(
    path: str | Path,
    beats: list[float],
    stems: dict[str, Path],
) -> StructureResult:
    """分析歌曲的段落结构"""
    audio = _load_audio(Path(path).expanduser())
    edges, times = _beat_edges(audio, beats)
    mix_chroma, mix_mfcc = _beat_features(audio, edges)
    mix_rms = _beat_rms(audio, edges)
    mix_ssm = _similarity(mix_chroma, mix_mfcc)

    ssms = _stem_ssms(stems, edges, len(audio))

    novelty = _combined_novelty(mix_ssm, ssms)
    boundaries = _boundaries(novelty, len(times) - 1)

    ssm = _combined_ssm(mix_ssm, ssms)
    similarity = _section_similarity(ssm, boundaries)
    groups = _group_sections(similarity)
    energies = np.array([
        float(mix_rms[left:right].mean())
        for left, right in zip(boundaries[:-1], boundaries[1:])
    ])
    labels = _section_labels(groups, energies)

    sections = []
    for index, (left, right) in enumerate(zip(boundaries[:-1], boundaries[1:])):
        sections.append(
            Section(
                start=round(float(times[left]), 3),
                end=round(float(times[right]), 3),
                label=labels[index],
            )
        )

    return StructureResult(
        model=MODEL,
        sections=_merge_adjacent(sections),
    )