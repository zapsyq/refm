"""按段落标签切分音频"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path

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


def split_sections(
    path: str | Path,
    song_id: str,
    workspace: Path,
    label: str,
    stem: str | None = None,
) -> SplitResult:
    """按段落标签切出音频"""
    sections, structure_model, sha256 = _load_structure(workspace, song_id)

    source_path = Path(path).expanduser()
    if stem is not None:
        source_path = workspace / "stems" / song_id / f"{stem}.wav"
        if not source_path.is_file():
            raise AnalysisError(f"未找到分轨: {stem}")

    try:
        result = split_audio(
            source_path,
            sections,
            label,
            workspace / "sections" / song_id,
            stem=stem,
        )
    except SplitError as exc:
        raise AnalysisError(str(exc)) from exc

    manifest = {
        "song_id": song_id,
        "path": str(Path(path).expanduser().resolve()),
        "source_path": str(source_path.resolve()),
        "sha256": sha256,
        "model": result.model,
        "label": result.label,
        "stem": stem,
        "structure_model": structure_model,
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