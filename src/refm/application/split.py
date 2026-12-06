"""按段落标签或时间区间切分音频"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path

from refm.application.beats import load_beats
from refm.application.errors import AnalysisError
from refm.domain.split import SplitResult
from refm.domain.structure import Section
from refm.engines.split import SplitError, split as split_audio


def _load_structure(
    workspace: Path,
    song_id: str,
) -> tuple[list[Section], str, str]:
    """读取段落结果"""
    path = workspace / "analysis" / f"{song_id}-structure.json"
    if not path.is_file():
        raise AnalysisError("未找到段落结果, 请先运行 refm structure")

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AnalysisError(f"读取段落结果失败: {exc}") from exc

    if not isinstance(payload, dict):
        raise AnalysisError("段落结果格式无效, 请重新运行 refm structure")
    if payload.get("song_id") != song_id:
        raise AnalysisError("段落结果与当前音频不匹配, 请重新运行 refm structure")

    raw = payload.get("sections")
    if not isinstance(raw, list) or not raw:
        raise AnalysisError("段落结果为空, 请重新运行 refm structure")

    sections = []
    for item in raw:
        if not isinstance(item, dict):
            raise AnalysisError("段落结果格式无效, 请重新运行 refm structure")
        try:
            sections.append(
                Section(
                    start=float(item["start"]),
                    end=float(item["end"]),
                    label=str(item.get("label", "section")),
                )
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise AnalysisError(
                "段落结果格式无效, 请重新运行 refm structure"
            ) from exc

    return (
        sections,
        str(payload.get("model", "")),
        str(payload.get("sha256", "")),
    )


def _source_path(
    path: str | Path,
    song_id: str,
    workspace: Path,
    stem: str | None,
) -> Path:
    """解析切分来源, 指定分轨时使用分轨 WAV"""
    if stem is None:
        return Path(path).expanduser()

    source_path = workspace / "stems" / song_id / f"{stem}.wav"
    if not source_path.is_file():
        raise AnalysisError(f"未找到分轨: {stem}")
    return source_path


def _cut(
    source_path: Path,
    sections: list[Section],
    label: str,
    workspace: Path,
    song_id: str,
    stem: str | None,
) -> SplitResult:
    """调用引擎切出音频"""
    try:
        return split_audio(
            source_path,
            sections,
            label,
            workspace / "sections" / song_id,
            stem=stem,
        )
    except SplitError as exc:
        raise AnalysisError(str(exc)) from exc


def _write_manifest(
    result: SplitResult,
    song_id: str,
    path: str | Path,
    source_path: Path,
    sha256: str,
    stem: str | None,
    extra: dict,
) -> SplitResult:
    """把切分结果写入清单"""
    manifest = {
        "song_id": song_id,
        "path": str(Path(path).expanduser().resolve()),
        "source_path": str(source_path.resolve()),
        "sha256": sha256,
        "model": result.model,
        "label": result.label,
        "stem": stem,
        **extra,
        "sections": [asdict(cut) for cut in result.sections],
    }
    manifest_path = Path(result.manifest_path)
    try:
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise AnalysisError(f"写入切分清单失败: {exc}") from exc

    return result


def _snap(value: float, beats: list[float]) -> float:
    """把时间吸附到最近的拍点"""
    return min(beats, key=lambda beat: abs(beat - value))


def split_sections(
    path: str | Path,
    song_id: str,
    workspace: Path,
    label: str,
    stem: str | None = None,
) -> SplitResult:
    """按段落标签切出音频"""
    sections, structure_model, sha256 = _load_structure(workspace, song_id)

    source_path = _source_path(path, song_id, workspace, stem)
    result = _cut(source_path, sections, label, workspace, song_id, stem)
    return _write_manifest(
        result,
        song_id,
        path,
        source_path,
        sha256,
        stem,
        {"structure_model": structure_model},
    )


def split_range(
    path: str | Path,
    song_id: str,
    workspace: Path,
    start: float,
    end: float,
    name: str,
    stem: str | None = None,
) -> SplitResult:
    """按时间区间切出音频, 起止吸附到最近的拍点"""
    if not name:
        raise AnalysisError("区间名称不能为空")
    if end <= start:
        raise AnalysisError("区间结束时间必须晚于开始时间")

    beats, sha256 = load_beats(workspace, song_id)
    snapped_start = _snap(start, beats)
    snapped_end = _snap(end, beats)
    if snapped_end <= snapped_start:
        raise AnalysisError("区间吸附后为空, 请扩大起止范围")

    section = Section(start=snapped_start, end=snapped_end, label=name)
    source_path = _source_path(path, song_id, workspace, stem)
    result = _cut(source_path, [section], name, workspace, song_id, stem)
    return _write_manifest(
        result,
        song_id,
        path,
        source_path,
        sha256,
        stem,
        {"requested_start": start, "requested_end": end},
    )
