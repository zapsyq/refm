"""歌曲生成: 统一各生成引擎的请求、输出与续查"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import cast

from refm.application.errors import AnalysisError
from refm.domain.generation import (
    GenerationRequest,
    GenerationResult,
    RemixRequest,
)
from refm.engines.ace import AceBackend
from refm.engines.generation import (
    EngineOutput,
    GenerationBackend,
    GenerationError,
    RemixBackend,
)
from refm.engines.mureka import MurekaBackend

ENGINES = ("ace", "mureka")
DEFAULT_ENGINE = "ace"
FORMATS = ("wav", "flac", "mp3")
DEFAULT_FORMAT = "wav"

PROMPT_MAX_CHARS = 2000
COUNT_MIN = 1
COUNT_MAX = 3

POLL_INTERVAL_SEC = 5.0
DEFAULT_TIMEOUT_SEC = 900.0

_BACKENDS: dict[str, GenerationBackend] = {
    "ace": AceBackend(),
    "mureka": MurekaBackend(),
}


def _get_backend(engine: str) -> GenerationBackend:
    """按名称取引擎"""
    backend = _BACKENDS.get(engine)
    if backend is None:
        raise AnalysisError(f"未知引擎: {engine}")
    return backend


def _read_metadata(path: Path) -> dict:
    """读取已有生成元数据, 不存在或无效时返回空字典"""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _clean_text(value: str | None) -> str | None:
    """去除首尾空白, 空字符串按未提供处理"""
    if value is None:
        return None
    text = value.strip()
    return text or None


def _build_request(
    prompt: str | None,
    *,
    model: str | None,
    lyrics: str | None,
    styles: list[str] | None,
    n: int,
    duration: int | None,
    seed: int | None,
    format: str,
    melody: str | None,
) -> GenerationRequest:
    """校验公共参数并归一化; 引擎特定的必填规则由引擎自己检查"""
    text = _clean_text(prompt) or ""
    if len(text) > PROMPT_MAX_CHARS:
        raise AnalysisError(f"提示词最大限制为 {PROMPT_MAX_CHARS} 个字符")
    if not COUNT_MIN <= n <= COUNT_MAX:
        raise AnalysisError(f"生成数量必须在 {COUNT_MIN} 到 {COUNT_MAX} 首之间")
    if format not in FORMATS:
        raise AnalysisError(f"未知下载格式: {format}")

    cleaned_styles = tuple(
        style for style in (item.strip() for item in (styles or [])) if style
    )
    return GenerationRequest(
        prompt=text,
        lyrics=_clean_text(lyrics),
        styles=cleaned_styles,
        model=_clean_text(model),
        n=n,
        duration=duration,
        seed=seed,
        format=format,
        melody=_clean_text(melody),
    )


def _check_support(backend: GenerationBackend, request: GenerationRequest) -> None:
    """拒绝引擎不支持的字段, 不静默忽略"""
    support = backend.support
    if request.lyrics is not None and not support.lyrics:
        raise AnalysisError(f"{backend.name} 引擎不支持 --lyrics")
    if request.styles and not support.styles:
        raise AnalysisError(f"{backend.name} 引擎不支持 --styles")
    if request.seed is not None and not support.seed:
        raise AnalysisError("--seed 仅用于 ace 引擎")
    if request.model is not None and not support.model:
        raise AnalysisError(f"{backend.name} 引擎不支持 --model")
    if request.melody is not None and not support.melody:
        raise AnalysisError("--melody 仅用于 mureka 引擎")


def _write_metadata(path: Path, metadata: dict) -> None:
    """写入生成元数据"""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise AnalysisError(f"写入生成元数据失败: {exc}") from exc


def _finish(
    backend_name: str,
    output: EngineOutput,
    metadata: dict,
) -> GenerationResult:
    """保存元数据并返回最终结果"""
    metadata_path = output.directory / "generation.json"
    metadata["songs"] = [asdict(song) for song in output.songs]
    _write_metadata(metadata_path, metadata)

    return GenerationResult(
        engine=backend_name,
        model=output.model,
        task_id=output.task_id,
        songs=list(output.songs),
        metadata_path=str(metadata_path),
    )


def generate_song(
    prompt: str | None,
    *,
    output_dir: str | Path,
    engine: str | None = None,
    model: str | None = None,
    lyrics: str | None = None,
    styles: list[str] | None = None,
    n: int = 1,
    duration: int | None = None,
    seed: int | None = None,
    format: str = DEFAULT_FORMAT,
    melody: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    poll_interval: float = POLL_INTERVAL_SEC,
) -> GenerationResult:
    """生成歌曲, 等待完成后下载音频并保存元数据"""
    backend = _get_backend(engine or DEFAULT_ENGINE)

    request = _build_request(
        prompt,
        model=model,
        lyrics=lyrics,
        styles=styles,
        n=n,
        duration=duration,
        seed=seed,
        format=format,
        melody=melody,
    )
    _check_support(backend, request)

    try:
        output = backend.generate(
            request,
            Path(output_dir),
            timeout=timeout,
            poll_interval=poll_interval,
        )
    except GenerationError as exc:
        raise AnalysisError(str(exc)) from exc

    metadata = {
        "engine": backend.name,
        "model": output.model,
        "task_id": output.task_id,
        "prompt": request.prompt,
        "lyrics": request.lyrics,
        "styles": list(request.styles),
        "melody": request.melody,
        "n": request.n,
        "duration": request.duration,
        "seed": request.seed,
        "format": request.format,
        **output.metadata,
    }
    return _finish(backend.name, output, metadata)


def resume_generation(
    task_id: str,
    *,
    output_dir: str | Path,
    engine: str | None = None,
    format: str = DEFAULT_FORMAT,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    poll_interval: float = POLL_INTERVAL_SEC,
) -> GenerationResult:
    """查询已有任务, 完成后下载音频, 不重新提交生成"""
    cleaned = task_id.strip()
    if not cleaned:
        raise AnalysisError("任务 ID 不能为空")
    if format not in FORMATS:
        raise AnalysisError(f"未知下载格式: {format}")

    target_dir = Path(output_dir).expanduser().resolve() / cleaned
    existing = _read_metadata(target_dir / "generation.json")
    engine_name = engine
    if not engine_name:
        saved = existing.get("engine")
        if isinstance(saved, str) and saved in _BACKENDS:
            engine_name = saved
        else:
            engine_name = DEFAULT_ENGINE
    backend = _get_backend(engine_name)

    try:
        output = backend.resume(
            cleaned,
            Path(output_dir),
            format=format,
            timeout=timeout,
            poll_interval=poll_interval,
        )
    except GenerationError as exc:
        raise AnalysisError(str(exc)) from exc

    metadata = {
        **existing,
        "engine": backend.name,
        "model": output.model,
        "task_id": output.task_id,
        "format": format,
        **output.metadata,
    }
    return _finish(backend.name, output, metadata)


def remix_song(
    source: str,
    prompt: str,
    *,
    output_dir: str | Path,
    model: str | None = None,
    lyrics: str | None = None,
    n: int = 1,
    format: str = DEFAULT_FORMAT,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    poll_interval: float = POLL_INTERVAL_SEC,
) -> GenerationResult:
    """通过 Mureka 对已有音频执行 Remix, 等待完成后下载音频并保存元数据"""
    backend = _get_backend("mureka")

    source_text = source.strip()
    if not source_text:
        raise AnalysisError("音频文件不能为空")
    if not COUNT_MIN <= n <= COUNT_MAX:
        raise AnalysisError(f"生成数量必须在 {COUNT_MIN} 到 {COUNT_MAX} 之间")
    if format not in FORMATS:
        raise AnalysisError(f"未知下载格式: {format}")

    request = RemixRequest(
        source=source_text,
        prompt=_clean_text(prompt) or "",
        lyrics=_clean_text(lyrics),
        model=_clean_text(model),
        n=n,
        format=format,
    )
    try:
        output = cast(RemixBackend, backend).remix(
            request,
            Path(output_dir),
            timeout=timeout,
            poll_interval=poll_interval,
        )
    except GenerationError as exc:
        raise AnalysisError(str(exc)) from exc

    metadata = {
        "engine": backend.name,
        "model": output.model,
        "task_id": output.task_id,
        "operation": "remix",
        "source": str(Path(request.source).expanduser().resolve()),
        "prompt": request.prompt,
        "lyrics": request.lyrics,
        "n": request.n,
        "format": request.format,
        **output.metadata,
    }
    return _finish(backend.name, output, metadata)


def list_models(engine: str | None = None) -> dict[str, object]:
    """查询引擎的模型列表与可用状态"""
    backend = _get_backend(engine or DEFAULT_ENGINE)
    try:
        return backend.list_models()
    except GenerationError as exc:
        raise AnalysisError(str(exc)) from exc