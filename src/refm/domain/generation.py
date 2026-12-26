"""歌曲生成模型"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GenerationRequest:
    """归一化后的歌曲生成请求"""

    prompt: str
    lyrics: str | None = None
    styles: tuple[str, ...] = ()
    model: str | None = None
    n: int = 1
    duration: int | None = None
    seed: int | None = None
    format: str = "wav"
    melody: str | None = None


@dataclass(frozen=True)
class RemixRequest:
    """归一化后的歌曲 Remix 请求"""

    source: str
    prompt: str
    lyrics: str | None = None
    model: str | None = None
    n: int = 1
    format: str = "wav"


@dataclass(frozen=True)
class GeneratedSong:
    """单首生成歌曲的本地文件与来源信息"""

    index: int
    id: str
    duration_ms: int
    url: str
    path: str


@dataclass(frozen=True)
class GenerationResult:
    """歌曲生成结果"""

    engine: str
    model: str
    task_id: str
    songs: list[GeneratedSong]
    metadata_path: str