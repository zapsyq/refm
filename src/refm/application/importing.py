"""导入本地音频，保存歌曲指纹及基础元数据"""

from __future__ import annotations

import hashlib
from pathlib import Path

from refm.domain.song import SongRecord
from refm.engines.pyav import AudioProbeError, probe_audio

# 计算 SHA-256 时的读取块大小
CHUNK_SIZE = 1024 * 1024


class AudioImportError(Exception):
    """导入失败时抛出的可读错误"""


def sha256_file(path: Path) -> str:
    """流式计算文件 SHA-256, 避免一次性读入大的音频文件"""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def import_audio(path: str | Path) -> SongRecord:
    """导入本地音频, 生成歌曲数据。"""
    audio_path = Path(path).expanduser()

    if not audio_path.exists():
        raise AudioImportError(f"文件不存在: {audio_path}")
    if not audio_path.is_file():
        raise AudioImportError(f"非文件: {audio_path}")

    try:
        info = probe_audio(audio_path)
    except AudioProbeError as exc:
        raise AudioImportError(str(exc)) from exc

    if info.sample_rate <= 0:
        raise AudioImportError("音频采样率无效")

    resolved = audio_path.resolve()
    digest = sha256_file(resolved)

    return SongRecord(
        song_id=f"song_{digest[:16]}",
        path=str(resolved),
        format=info.format,
        sha256=digest,
        size_bytes=resolved.stat().st_size,
        duration_sec=info.duration_sec,
        sample_rate=info.sample_rate,
        channels=info.channels,
        bits_per_sample=info.bits_per_sample,
        frames=info.frames,
    )
