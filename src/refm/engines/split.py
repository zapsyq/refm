"""按段落时间切分音频并导出 WAV"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from refm.domain.split import Cut, SplitResult
from refm.domain.structure import Section
from refm.engines.pyav import AudioDecodeError, decode_audio

MODEL = "audio-split"
# 输出 WAV 的位深
SUBTYPE = "PCM_24"


class SplitError(Exception):
    """音频切分失败"""


def _ensure_available():
    """确认 soundfile 可用"""
    try:
        import soundfile
    except ImportError as exc:
        raise SplitError("缺少 soundfile 库") from exc
    return soundfile


def _cut_plan(
    boundaries: list[float],
    sample_rate: int,
    total: int,
) -> tuple[list[float], list[int]]:
    """添加首尾时间并计算切采样点"""
    duration = total / sample_rate
    times = [0.0] + boundaries + [duration]

    if any(time <= 0.0 or time >= duration for time in boundaries):
        raise SplitError("段落边界超出音频范围")
    if any(right <= left for left, right in zip(times, times[1:])):
        raise SplitError("段落边界重复或倒序")

    samples = [min(total, max(0, round(time * sample_rate))) for time in times]
    samples[0] = 0
    samples[-1] = total
    if any(right <= left for left, right in zip(samples, samples[1:])):
        raise SplitError("切点间距小于一个采样")

    return times, samples


def _write_segments(
    audio: np.ndarray,
    sample_rate: int,
    segments: list[tuple[int, int]],
    paths: list[Path],
) -> None:
    """按采样区间把音频写成 WAV"""
    soundfile = _ensure_available()

    for (start, stop), path in zip(segments, paths):
        data = audio[start:stop]
        # 切出多维数据统一压成一维
        if data.ndim == 2 and data.shape[1] == 1:
            data = data[:, 0]

        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            soundfile.write(path, data, sample_rate, subtype=SUBTYPE)
        except Exception as exc:
            raise SplitError(f"写入音频失败: {exc}") from exc


def split(
    path: str | Path,
    sections: list[Section],
    label: str,
    output_root: Path,
    stem: str | None = None,
) -> SplitResult:
    """按段落标签切出音频"""
    if not label:
        raise SplitError("标签不能为空")

    matches = [
        (index, section)
        for index, section in enumerate(sections)
        if section.label == label
    ]
    if not matches:
        available = sorted({section.label for section in sections})
        raise SplitError(f"未找到标签: {label}; 可用标签: {', '.join(available)}")

    try:
        audio, sample_rate = decode_audio(path)
    except AudioDecodeError as exc:
        raise SplitError(str(exc)) from exc

    total = int(audio.shape[0])
    # 所有段落的结束时间
    boundaries = [section.end for section in sections[:-1]]
    # 计算切点时间
    times, samples = _cut_plan(boundaries, sample_rate, total)

    output_dir = (output_root / label / stem).resolve() if stem else (
        output_root / label
    ).resolve()
    names = [f"{label}_{number}" for number in range(1, len(matches) + 1)]
    paths = [output_dir / f"{name}.wav" for name in names]
    segments = [
        (samples[index], samples[index + 1])
        for index, _ in matches
    ]

    _write_segments(audio, sample_rate, segments, paths)

    cuts = []
    for (index, _), name, path, (start_sample, end_sample) in zip(
        matches, names, paths, segments
    ):
        cuts.append(
            Cut(
                name=name,
                label=label,
                section_index=index,
                start=round(times[index], 3),
                end=round(times[index + 1], 3),
                start_sample=start_sample,
                end_sample=end_sample,
                path=str(path),
            )
        )

    return SplitResult(
        model=MODEL,
        label=label,
        manifest_path=str(output_dir / "manifest.json"),
        sections=cuts,
    )