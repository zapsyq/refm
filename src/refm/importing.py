"""导入本地音频，保存歌曲指纹及基础元数据"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from refm.audio import AudioProbeError, probe_audio

# 计算 SHA-256 时的读取块大小
CHUNK_SIZE = 1024 * 1024


class AudioImportError(Exception):
    """导入失败时抛出的可读错误"""


@dataclass(frozen=True)
class SongRecord:
    """歌曲指纹及基础元数据"""

    song_id: str
    path: str
    format: str
    sha256: str
    size_bytes: int
    duration_sec: float
    sample_rate: int
    channels: int
    bits_per_sample: int | None
    frames: int | None

    def to_dict(self) -> dict[str, Any]:
        """将歌曲元数据对象转换为字典"""
        return asdict(self)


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


def load_song_record(workspace: Path, song_id: str) -> SongRecord:
    """读取已导入的歌曲记录"""
    record_path = workspace / "songs" / f"{song_id}.json"
    if not record_path.exists():
        raise AudioImportError(f"未找到歌曲记录: {record_path}")
    try:
        data = json.loads(record_path.read_text(encoding="utf-8"))
        return SongRecord(**data)
    except (OSError, ValueError, TypeError) as exc:
        raise AudioImportError(f"歌曲记录损坏: {record_path}") from exc


def save_song_record(record: SongRecord, workspace: Path) -> Path:
    """歌曲数据写入 <workspace>/songs/<song_id>.json"""
    songs_dir = workspace / "songs"
    songs_dir.mkdir(parents=True, exist_ok=True)
    record_path = songs_dir / f"{record.song_id}.json"
    record_path.write_text(
        json.dumps(record.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return record_path
