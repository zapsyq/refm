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


def _section_samples(
    section: Section,
    sample_rate: int,
    total: int,
) -> tuple[int, int]:
    """把段落起止时间换算成采样点"""
    start = min(total, max(0, round(section.start * sample_rate)))
    end = min(total, max(0, round(section.end * sample_rate)))
    if end <= start:
        raise SplitError(f"段落区间无效: {section.start} - {section.end}")
    return start, end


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
    output_name: str | None = None,
) -> SplitResult:
    """按段落标签切出音频; output_name 用于单段切分时指定输出名"""
    if not label:
        raise SplitError("标签不能为空")
    if output_name is not None and not output_name:
        raise SplitError("输出名称不能为空")

    matches = [
        (index, section)
        for index, section in enumerate(sections)
        if section.label == label
    ]
    if not matches:
        available = sorted({section.label for section in sections})
        raise SplitError(f"未找到标签: {label}; 可用标签: {', '.join(available)}")
    if output_name is not None and len(matches) != 1:
        raise SplitError("输出名称只能用于单段切分")

    try:
        audio, sample_rate = decode_audio(path)
    except AudioDecodeError as exc:
        raise SplitError(str(exc)) from exc

    total = int(audio.shape[0])
    # 每个匹配段按自己的起止时间换算采样点, 不要求段落首尾相连
    segments = [
        _section_samples(section, sample_rate, total)
        for _, section in matches
    ]

    output_dir = (output_root / label / stem).resolve() if stem else (
        output_root / label
    ).resolve()
    if output_name is not None:
        names = [output_name]
    else:
        names = [f"{label}_{number}" for number in range(1, len(matches) + 1)]
    paths = [output_dir / f"{name}.wav" for name in names]

    _write_segments(audio, sample_rate, segments, paths)

    cuts = []
    for (index, section), name, output_path, (start_sample, end_sample) in zip(
        matches, names, paths, segments
    ):
        cuts.append(
            Cut(
                name=name,
                label=label,
                section_index=index,
                start=round(section.start, 3),
                end=round(section.end, 3),
                start_sample=start_sample,
                end_sample=end_sample,
                path=str(output_path),
            )
        )

    return SplitResult(
        model=MODEL,
        label=label,
        manifest_path=str(output_dir / "manifest.json"),
        sections=cuts,
    )
