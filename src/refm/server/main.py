"""REFM MCP 服务入口"""

from __future__ import annotations

from dataclasses import asdict
from typing import Literal

from mcp.server.mcpserver import MCPServer

from refm.application.analysis import save_analysis
from refm.application.bpm import estimate_bpm
from refm.application.chords import analyze_chords
from refm.application.errors import AnalysisError, AudioImportError
from refm.application.generation import (
    DEFAULT_TIMEOUT_SEC,
    generate_song,
    remix_song,
    resume_generation,
)
from refm.application.importing import import_audio
from refm.application.key import estimate_key
from refm.application.midi import transcribe_audio
from refm.application.split import split_range, split_sections
from refm.application.stems import REUSED_WEIGHT_NOTE, separate_stems
from refm.application.structure import analyze_structure
from refm.application.workspace import prepare_project, resolve_workspace
from refm.contracts.tools import (
    BPM_TOOL,
    CHORDS_TOOL,
    GENERATE_TOOL,
    KEY_TOOL,
    MIDI_TOOL,
    REMIX_TOOL,
    SPLIT_TOOL,
    STEMS_TOOL,
    STRUCTURE_TOOL,
)
from refm.domain.generation import GenerationResult
from refm.encoding import configure_stdio

mcp = MCPServer("refm")


def _error(tool: str, exc: Exception) -> RuntimeError:
    """把业务异常转成 MCP 能返回的错误"""
    return RuntimeError(f"{tool}: {exc}")


@mcp.tool(name=BPM_TOOL.name, title=BPM_TOOL.title, description=BPM_TOOL.description)
def bpm(
    path: str,
    engine: Literal["librosa", "muscriptor"] = "librosa",
    stem: str | None = None,
    workspace: str | None = None,
) -> dict:
    """分析音频的 BPM 和拍点"""
    try:
        record = import_audio(path)
        workspace_path = prepare_project(workspace, record)
        result = estimate_bpm(
            record.path,
            engine=engine,
            workspace=workspace_path,
            stem=stem,
        )
    except (AudioImportError, AnalysisError) as exc:
        raise _error(BPM_TOOL.name, exc) from exc

    fields = {
        "model": result.model,
        "bpm": result.bpm,
        "beat_count": result.beat_count,
        "beats": result.beats,
        "sample_rate": 22050,
    }
    if stem:
        fields["stem"] = stem
    result_path = save_analysis("bpm", fields, workspace_path)

    return {
        "song_id": record.song_id,
        "path": record.path,
        "bpm": result.bpm,
        "beat_count": result.beat_count,
        "beats": result.beats,
        "model": result.model,
        "stem": stem,
        "result_path": str(result_path),
    }


@mcp.tool(name=KEY_TOOL.name, title=KEY_TOOL.title, description=KEY_TOOL.description)
def key(path: str, workspace: str | None = None) -> dict:
    """分析音频的调性"""
    try:
        record = import_audio(path)
        workspace_path = prepare_project(workspace, record)
        result = estimate_key(record.path)
    except (AudioImportError, AnalysisError) as exc:
        raise _error(KEY_TOOL.name, exc) from exc

    fields = {
        "model": result.model,
        "tonic": result.tonic,
        "mode": result.mode,
        "confidence": result.confidence,
        "sample_rate": 22050,
    }
    result_path = save_analysis("key", fields, workspace_path)

    return {
        "song_id": record.song_id,
        "path": record.path,
        "tonic": result.tonic,
        "mode": result.mode,
        "confidence": result.confidence,
        "model": result.model,
        "result_path": str(result_path),
    }


@mcp.tool(name=STEMS_TOOL.name, title=STEMS_TOOL.title, description=STEMS_TOOL.description)
def stems(
    path: str,
    engine: Literal["demucs", "pymss"] = "demucs",
    model: str | None = None,
    workspace: str | None = None,
) -> dict:
    """分离音频的四条分轨"""
    try:
        record = import_audio(path)
        workspace_path = prepare_project(workspace, record)
        result = separate_stems(
            record.path,
            workspace_path,
            engine=engine,
            model=model,
        )
    except (AudioImportError, AnalysisError) as exc:
        raise _error(STEMS_TOOL.name, exc) from exc

    payload = {
        "song_id": record.song_id,
        "path": record.path,
        "engine": result.engine,
        "model": result.model,
        "stems": result.stems,
    }

    # pymss 指定的模型与 demucs 默认模型相同时会复用本地权重, 这里说明一下
    if engine != result.engine:
        payload["note"] = REUSED_WEIGHT_NOTE

    return payload


@mcp.tool(name=MIDI_TOOL.name, title=MIDI_TOOL.title, description=MIDI_TOOL.description)
def midi(
    path: str,
    engine: Literal["basic-pitch", "muscriptor"] = "basic-pitch",
    model: str | None = None,
    bpm: float | None = None,
    workspace: str | None = None,
) -> dict:
    """把音频转成 MIDI"""
    try:
        record = import_audio(path)
        workspace_path = prepare_project(workspace, record)
        result = transcribe_audio(
            record.path,
            workspace_path,
            engine=engine,
            model=model,
            bpm=bpm,
        )
    except (AudioImportError, AnalysisError) as exc:
        raise _error(MIDI_TOOL.name, exc) from exc

    return {
        "song_id": record.song_id,
        "path": record.path,
        "model": result.model,
        "midi_path": result.midi_path,
        "note_count": result.note_count,
    }


@mcp.tool(name=CHORDS_TOOL.name, title=CHORDS_TOOL.title, description=CHORDS_TOOL.description)
def chords(
    midi_path: str,
    workspace: str | None = None,
    bpm: float | None = None,
) -> dict:
    """把杂乱的 MIDI 量化成和弦长音"""
    try:
        output_path = analyze_chords(
            midi_path,
            resolve_workspace(workspace, midi_path),
            bpm=bpm,
        )
    except AnalysisError as exc:
        raise _error(CHORDS_TOOL.name, exc) from exc

    return {
        "midi_path": str(output_path),
    }


@mcp.tool(
    name=STRUCTURE_TOOL.name,
    title=STRUCTURE_TOOL.title,
    description=STRUCTURE_TOOL.description,
)
def structure(path: str, workspace: str | None = None) -> dict:
    """分析歌曲的段落结构"""
    try:
        record = import_audio(path)
        workspace_path = prepare_project(workspace, record)
        result = analyze_structure(record.path, workspace_path)
    except (AudioImportError, AnalysisError) as exc:
        raise _error(STRUCTURE_TOOL.name, exc) from exc

    fields = {
        "model": result.model,
        "sections": [asdict(section) for section in result.sections],
    }
    result_path = save_analysis("structure", fields, workspace_path)

    return {
        "song_id": record.song_id,
        "path": record.path,
        "model": result.model,
        "sections": [asdict(section) for section in result.sections],
        "result_path": str(result_path),
    }


@mcp.tool(
    name=SPLIT_TOOL.name,
    title=SPLIT_TOOL.title,
    description=SPLIT_TOOL.description,
)
def split(
    path: str,
    label: str | None = None,
    start: float | None = None,
    end: float | None = None,
    name: str | None = None,
    stem: str | None = None,
    workspace: str | None = None,
) -> dict:
    """按段落标签或时间区间切分音频"""
    try:
        if label is not None and (start is not None or end is not None):
            raise AnalysisError("label 与 start/end 不能同时提供")
        if label is None and (start is None or end is None):
            raise AnalysisError("需要提供 label, 或同时提供 start 和 end")
        if label is None and name is None:
            raise AnalysisError("区间模式需要提供 name")
        if name is not None and label is not None:
            raise AnalysisError("name 仅用于区间模式")

        record = import_audio(path)
        workspace_path = prepare_project(workspace, record)
        if label is not None:
            result = split_sections(
                record.path,
                workspace_path,
                label,
                stem=stem,
            )
        else:
            result = split_range(
                record.path,
                workspace_path,
                start,
                end,
                stem=stem,
                name=name,
            )
    except (AudioImportError, AnalysisError) as exc:
        raise _error(SPLIT_TOOL.name, exc) from exc

    return {
        "song_id": record.song_id,
        "path": record.path,
        "model": result.model,
        "label": result.label,
        "stem": stem,
        "manifest_path": result.manifest_path,
        "sections": [asdict(cut) for cut in result.sections],
    }


def _generation_payload(result: GenerationResult) -> dict:
    """组装生成或 Remix 工具返回值"""
    return {
        "engine": result.engine,
        "model": result.model,
        "task_id": result.task_id,
        "songs": [asdict(song) for song in result.songs],
        "metadata_path": result.metadata_path,
    }


@mcp.tool(
    name=GENERATE_TOOL.name,
    title=GENERATE_TOOL.title,
    description=GENERATE_TOOL.description,
)
def generate(
    output_dir: str,
    prompt: str = "",
    engine: Literal["ace", "mureka"] | None = None,
    model: str | None = None,
    lyrics: str | None = None,
    styles: list[str] | None = None,
    n: int = 1,
    duration: int | None = None,
    seed: int | None = None,
    format: Literal["wav", "flac", "mp3"] = "wav",
    melody: str | None = None,
    task_id: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SEC,
) -> dict:
    """调用本地 ACE Music 服务或 Mureka API 生成歌曲"""
    try:
        if task_id is not None:
            result = resume_generation(
                task_id,
                output_dir=output_dir,
                engine=engine,
                format=format,
                timeout=timeout,
            )
        else:
            result = generate_song(
                prompt,
                output_dir=output_dir,
                engine=engine,
                model=model,
                lyrics=lyrics,
                styles=styles,
                n=n,
                duration=duration,
                seed=seed,
                format=format,
                melody=melody,
                timeout=timeout,
            )
    except AnalysisError as exc:
        raise _error(GENERATE_TOOL.name, exc) from exc

    return _generation_payload(result)


@mcp.tool(
    name=REMIX_TOOL.name,
    title=REMIX_TOOL.title,
    description=REMIX_TOOL.description,
)
def remix(
    source: str,
    prompt: str,
    output_dir: str,
    model: str | None = None,
    lyrics: str | None = None,
    n: int = 1,
    format: Literal["wav", "flac", "mp3"] = "wav",
    timeout: float = DEFAULT_TIMEOUT_SEC,
) -> dict:
    """调用 Mureka API 对已有音频执行 Remix"""
    try:
        result = remix_song(
            source,
            prompt,
            output_dir=output_dir,
            model=model,
            lyrics=lyrics,
            n=n,
            format=format,
            timeout=timeout,
        )
    except AnalysisError as exc:
        raise _error(REMIX_TOOL.name, exc) from exc

    return _generation_payload(result)


def main() -> None:
    """以 stdio 启动 MCP 服务"""
    configure_stdio()
    mcp.run()


if __name__ == "__main__":
    main()
