"""
REFM 命令行入口
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from refm import __version__
from refm.application.analysis import save_analysis
from refm.application.workspace import prepare_project, resolve_workspace
from refm.domain.generation import GenerationResult
from refm.domain.key import KeyResult
from refm.domain.midi import MidiResult
from refm.domain.stems import StemResult
from refm.domain.structure import StructureResult
from refm.encoding import configure_stdio

USAGE = """REFM - Reverse Engineering For Music

用法:
  python -m refm.cli version
  python -m refm.cli bpm <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
      [--engine librosa|muscriptor]
  python -m refm.cli key <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
  python -m refm.cli stems <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
      [--engine demucs|pymss] [--model NAME]
  python -m refm.cli midi <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
      [--engine basic-pitch|muscriptor] [--model PATH] [--bpm N]
  python -m refm.cli chords <song.mid> [--json] [--workspace DIR] [--bpm N]
  python -m refm.cli structure <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
  python -m refm.cli split <song.wav|song.mp3|song.m4a|song.flac> --label LABEL
      [--stem STEM] [--json] [--workspace DIR]
  python -m refm.cli split <song.wav|song.mp3|song.m4a|song.flac> --start TIME --end TIME --name NAME
      [--stem STEM] [--json] [--workspace DIR]
  python -m refm.cli generate [prompt] [--engine ace|mureka] [--model MODEL]
      [--styles STYLE,...] [--lyrics TEXT | --lyrics-file PATH] [--melody FILE]
      [--n 1] [--duration SEC] [--seed N] [--format wav|flac|mp3] [--output DIR]
      [--task-id ID] [--list-models] [--timeout SEC] [--json]
  python -m refm.cli remix <song.wav|song.mp3|song.m4a|song.flac> --prompt TEXT
      [--lyrics TEXT | --lyrics-file PATH] [--model mureka-8|mureka-9.5]
      [--n 1] [--format wav|flac|mp3] [--output DIR]
      [--timeout SEC] [--json]
  python -m refm.cli setup ace [--yes] [--json]
  python -m refm.cli mcp

"""


def _configure_utf8() -> None:
    """设置终端和标准输出为 UTF-8, 防止中文乱码。"""
    if sys.platform == "win32":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleOutputCP(65001)
            kernel32.SetConsoleCP(65001)
        except Exception:
            # 某些终端没有真正的控制台句柄，忽略即可
            pass

    configure_stdio()


def _tool_parser(
    prog: str,
    description: str,
    path_help: str = "音频文件路径",
) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=prog, description=description)
    parser.add_argument("path", help=path_help)
    parser.add_argument(
        "--workspace",
        type=Path,
        default=None,
        help="项目目录, 默认在当前目录下按歌名创建",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    return parser


def _save_key_result(
    result: KeyResult,
    workspace: Path,
) -> Path:
    """结果写入 <project>/analysis/key.json"""
    fields = {
        **asdict(result),
        "sample_rate": 22050,
    }
    return save_analysis("key", fields, workspace)


def _save_stems_result(
    result: StemResult,
    workspace: Path,
) -> Path:
    """结果写入 <project>/analysis/stems.json"""
    fields = {
        "engine": result.engine,
        "model": result.model,
        "stems": result.stems,
    }
    return save_analysis("stems", fields, workspace)


def _save_midi_result(
    result: MidiResult,
    workspace: Path,
) -> Path:
    """结果写入 <project>/analysis/midi-<name>.json"""
    fields = {
        "model": result.model,
        "midi_path": result.midi_path,
        "note_count": result.note_count,
    }
    return save_analysis(f"midi-{Path(result.midi_path).stem}", fields, workspace)


def _save_structure_result(
    result: StructureResult,
    workspace: Path,
) -> Path:
    """结果写入 <project>/analysis/structure.json"""
    fields = {
        "model": result.model,
        "sections": [asdict(section) for section in result.sections],
    }
    return save_analysis("structure", fields, workspace)


def _run_bpm(argv: list[str]) -> int:
    parser = _tool_parser("refm bpm", "分析音频的 BPM 和拍点")
    parser.add_argument(
        "--engine",
        choices=("librosa", "muscriptor"),
        default="librosa",
        help="BPM 检测引擎",
    )
    parser.add_argument(
        "--stem",
        default=None,
        help="用分轨估计 BPM, 如 drums",
    )
    args = parser.parse_args(argv)

    from refm.application.errors import AnalysisError, AudioImportError
    from refm.application.bpm import estimate_bpm
    from refm.application.importing import import_audio

    try:
        record = import_audio(args.path)
        workspace = prepare_project(args.workspace, record)
        result = estimate_bpm(
            record.path,
            engine=args.engine,
            workspace=workspace,
            stem=args.stem,
        )
    except (AudioImportError, AnalysisError) as exc:
        print(f"分析失败: {exc}", file=sys.stderr)
        return 1

    fields = {
        **asdict(result),
        "sample_rate": 22050,
    }
    if args.stem:
        fields["stem"] = args.stem
    result_path = save_analysis("bpm", fields, workspace)

    if args.json:
        payload = {
            "song_id": record.song_id,
            "path": record.path,
            "model": result.model,
            "bpm": result.bpm,
            "beat_count": result.beat_count,
            "beats": result.beats,
            "stem": args.stem,
            "result_path": str(result_path),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"歌曲: {record.path}")
        print(f"模型: {result.model}")
        if args.stem:
            print(f"BPM 来源: {args.stem}")
        print(f"BPM: {result.bpm}")
        print(f"拍点: {result.beat_count}")
        print(f"结果: {result_path}")
    return 0


def _run_key(argv: list[str]) -> int:
    args = _tool_parser("refm key", "分析音频的调性").parse_args(argv)

    from refm.application.errors import AnalysisError, AudioImportError
    from refm.application.importing import import_audio
    from refm.application.key import estimate_key

    try:
        record = import_audio(args.path)
        workspace = prepare_project(args.workspace, record)
        result = estimate_key(record.path)
    except (AudioImportError, AnalysisError) as exc:
        print(f"分析失败: {exc}", file=sys.stderr)
        return 1

    result_path = _save_key_result(result, workspace)

    if args.json:
        payload = {
            "song_id": record.song_id,
            "path": record.path,
            "model": result.model,
            "tonic": result.tonic,
            "mode": result.mode,
            "confidence": result.confidence,
            "result_path": str(result_path),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"歌曲: {record.path}")
        print(f"模型: {result.model}")
        print(f"调性: {result.tonic} {result.mode}（置信度 {result.confidence:.2f}）")
        print(f"结果: {result_path}")
    return 0


def _run_stems(argv: list[str]) -> int:
    parser = _tool_parser("refm stems", "分离音频的四条分轨")
    parser.add_argument(
        "--engine",
        choices=("demucs", "pymss"),
        default="demucs",
        help="分轨引擎; pymss 需要可选依赖, 由第三方清单决定模型列表",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="pymss 引擎的模型名, 使用 pymss 时必填",
    )
    args = parser.parse_args(argv)

    from refm.application.errors import AnalysisError, AudioImportError
    from refm.application.importing import import_audio
    from refm.application.stems import REUSED_WEIGHT_NOTE, separate_stems

    try:
        record = import_audio(args.path)
        workspace = prepare_project(args.workspace, record)
        result = separate_stems(
            record.path,
            workspace,
            engine=args.engine,
            model=args.model,
        )
    except (AudioImportError, AnalysisError) as exc:
        print(f"分轨失败: {exc}", file=sys.stderr)
        return 1

    result_path = _save_stems_result(result, workspace)

    # pymss 指定的模型与 demucs 默认模型相同时会复用本地权重, 添加提示
    note = ""
    if args.engine != result.engine:
        note = REUSED_WEIGHT_NOTE

    if args.json:
        payload = {
            "song_id": record.song_id,
            "path": record.path,
            "model": result.model,
            "engine": result.engine,
            "stems": result.stems,
            "result_path": str(result_path),
        }
        if note:
            payload["note"] = note
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"歌曲: {record.path}")
        print(f"引擎: {result.engine}")
        print(f"模型: {result.model}")
        if note:
            print(f"说明: {note}")
        for name, path in result.stems.items():
            print(f"{name}: {path}")
        print(f"结果: {result_path}")
    return 0


def _run_midi(argv: list[str]) -> int:
    parser = _tool_parser("refm midi", "把音频转成 MIDI")
    parser.add_argument(
        "--engine",
        choices=("basic-pitch", "muscriptor"),
        default="basic-pitch",
        help="转谱引擎",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="MuScriptor 模型: small/medium/large 或本地文件路径",
    )
    parser.add_argument(
        "--bpm",
        type=float,
        default=None,
        help="MIDI 速度, 默认 120",
    )
    args = parser.parse_args(argv)

    if args.engine != "muscriptor" and args.model is not None:
        print("--model 只适用于 muscriptor", file=sys.stderr)
        return 2

    if args.engine == "muscriptor" and args.model is None:
        print("muscriptor 需要指定 --model", file=sys.stderr)
        return 2

    if args.bpm is not None and not 20 <= args.bpm <= 400:
        print("BPM 必须在 20 到 400 之间", file=sys.stderr)
        return 2

    from refm.application.errors import AnalysisError, AudioImportError
    from refm.application.importing import import_audio
    from refm.application.midi import transcribe_audio

    try:
        record = import_audio(args.path)
        workspace = prepare_project(args.workspace, record)
        result = transcribe_audio(
            record.path,
            workspace,
            engine=args.engine,
            model=args.model,
            bpm=args.bpm,
        )
    except (AudioImportError, AnalysisError) as exc:
        print(f"转谱失败: {exc}", file=sys.stderr)
        return 1

    result_path = _save_midi_result(result, workspace)

    if args.json:
        payload = {
            "song_id": record.song_id,
            "path": record.path,
            "model": result.model,
            "midi_path": result.midi_path,
            "note_count": result.note_count,
            "result_path": str(result_path),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"歌曲: {record.path}")
        print(f"模型: {result.model}")
        print(f"音符: {result.note_count}")
        print(f"MIDI: {result.midi_path}")
        print(f"结果: {result_path}")
    return 0


def _run_chords(argv: list[str]) -> int:
    parser = _tool_parser(
        "refm chords",
        "将 MIDI 量化成和弦长音",
        path_help="MIDI 文件路径",
    )
    parser.add_argument(
        "--bpm",
        type=float,
        default=None,
        help="MIDI 速度, 默认使用 MIDI 内记录的速度",
    )
    args = parser.parse_args(argv)

    if args.bpm is not None and not 20 <= args.bpm <= 400:
        print("BPM 必须在 20 到 400 之间", file=sys.stderr)
        return 2

    from refm.application.chords import analyze_chords
    from refm.application.errors import AnalysisError

    workspace = resolve_workspace(args.workspace, args.path)

    try:
        midi_output = analyze_chords(args.path, workspace, bpm=args.bpm)
    except AnalysisError as exc:
        print(f"和弦量化失败: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({"midi_path": str(midi_output)}, ensure_ascii=False))
    else:
        print(f"和弦 MIDI: {midi_output}")
    return 0


def _run_structure(argv: list[str]) -> int:
    args = _tool_parser(
        "refm structure",
        "分析歌曲的段落结构 (需要先保存 BPM 和分轨)",
    ).parse_args(argv)

    from refm.application.errors import AnalysisError, AudioImportError
    from refm.application.importing import import_audio
    from refm.application.structure import analyze_structure

    try:
        record = import_audio(args.path)
        workspace = prepare_project(args.workspace, record)
        result = analyze_structure(record.path, workspace)
    except (AudioImportError, AnalysisError) as exc:
        print(f"段落分析失败: {exc}", file=sys.stderr)
        return 1

    result_path = _save_structure_result(result, workspace)

    if args.json:
        payload = {
            "song_id": record.song_id,
            "path": record.path,
            "model": result.model,
            "sections": [asdict(section) for section in result.sections],
            "result_path": str(result_path),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"歌曲: {record.path}")
        print(f"模型: {result.model}")
        print("段落:")
        for section in result.sections:
            print(
                f"  {section.start:7.2f}-{section.end:7.2f}  "
                f"{section.label}"
            )
        print(f"结果: {result_path}")
    return 0


def _timecode(value: str) -> float:
    """把 90 或 1:30 解析成秒"""
    try:
        if ":" in value:
            minutes, rest = value.split(":", 1)
            total = float(minutes) * 60 + float(rest)
        else:
            total = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"时间格式无效: {value}") from None

    if total < 0:
        raise argparse.ArgumentTypeError(f"时间不能为负: {value}")
    return total


def _run_split(argv: list[str]) -> int:
    parser = _tool_parser("refm split", "按段落标签或时间区间切分音频")
    parser.add_argument(
        "--label",
        default=None,
        help="要切分的段落标签, 如 chorus",
    )
    parser.add_argument(
        "--start",
        type=_timecode,
        default=None,
        help="区间开始, 如 90 或 1:30",
    )
    parser.add_argument(
        "--end",
        type=_timecode,
        default=None,
        help="区间结束, 如 120 或 2:00",
    )
    parser.add_argument(
        "--name",
        default=None,
        help="区间模式的输出名称, 必填",
    )
    parser.add_argument(
        "--stem",
        default=None,
        help="切指定分轨, 如 other",
    )
    args = parser.parse_args(argv)

    if args.label is not None and (args.start is not None or args.end is not None):
        print("--label 与 --start/--end 不能同时使用", file=sys.stderr)
        return 2
    if args.label is None and (args.start is None or args.end is None):
        print("需要 --label, 或同时提供 --start 和 --end", file=sys.stderr)
        return 2
    if args.label is None and args.name is None:
        print("区间模式需要 --name", file=sys.stderr)
        return 2
    if args.name is not None and args.label is not None:
        print("--name 仅用于区间模式", file=sys.stderr)
        return 2

    from refm.application.errors import AnalysisError, AudioImportError
    from refm.application.importing import import_audio
    from refm.application.split import split_range, split_sections

    try:
        record = import_audio(args.path)
        workspace = prepare_project(args.workspace, record)
        if args.label is not None:
            result = split_sections(
                record.path,
                workspace,
                args.label,
                stem=args.stem,
            )
        else:
            result = split_range(
                record.path,
                workspace,
                args.start,
                args.end,
                stem=args.stem,
                name=args.name,
            )
    except (AudioImportError, AnalysisError) as exc:
        print(f"切分失败: {exc}", file=sys.stderr)
        return 1

    if args.json:
        payload = {
            "song_id": record.song_id,
            "path": record.path,
            "model": result.model,
            "label": result.label,
            "stem": args.stem,
            "manifest_path": result.manifest_path,
            "sections": [asdict(cut) for cut in result.sections],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"歌曲: {record.path}")
        print(f"标签: {result.label}")
        print(f"来源: {args.stem or '整曲'}")
        print("切分:")
        for cut in result.sections:
            print(f"  {cut.start:7.2f}-{cut.end:7.2f}  {cut.name}  {cut.path}")
        print(f"清单: {result.manifest_path}")
    return 0


def _emit_generation_result(
    result: GenerationResult,
    as_json: bool,
) -> None:
    """输出生成或 Remix 结果"""
    if as_json:
        payload = {
            "engine": result.engine,
            "model": result.model,
            "task_id": result.task_id,
            "songs": [asdict(song) for song in result.songs],
            "metadata_path": result.metadata_path,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    print(f"引擎: {result.engine}")
    print(f"模型: {result.model}")
    print(f"任务: {result.task_id}")
    print("歌曲:")
    for song in result.songs:
        print(f"  {song.path}")
    print(f"元数据: {result.metadata_path}")


def _run_generate(argv: list[str]) -> int:
    from refm.application.errors import AnalysisError
    from refm.application.generation import (
        DEFAULT_TIMEOUT_SEC,
        ENGINES,
        FORMATS,
        generate_song,
        list_models,
        resume_generation,
    )
    from refm.engines.ace import MODELS as ACE_MODELS
    from refm.engines.mureka import MODELS as MUREKA_MODELS
    from refm.engines.mureka import STYLES as MUREKA_STYLES

    parser = argparse.ArgumentParser(
        prog="refm generate",
        description="调用本地 ACE Music 服务或 Mureka API 生成歌曲",
    )
    parser.add_argument(
        "prompt",
        nargs="?",
        default=None,
        help="生成提示词, 最长 2000 个字符",
    )
    parser.add_argument(
        "--engine",
        choices=ENGINES,
        default=None,
        help="生成引擎, 默认 ace; 续查时按已有元数据识别",
    )
    parser.add_argument(
        "--model",
        default=None,
        help=(
            "生成模型; ace 可选 " + ", ".join(ACE_MODELS)
            + "; mureka 可选 " + ", ".join(MUREKA_MODELS)
        ),
    )
    parser.add_argument(
        "--styles",
        default=None,
        help=(
            "风格, 逗号分隔; ace 并入提示词, mureka 可选值: "
            + ", ".join(MUREKA_STYLES)
        ),
    )
    parser.add_argument(
        "--lyrics",
        default=None,
        help=(
            "歌词文本; mureka 提供歌词时走歌词生成歌曲接口, "
            "配合 --melody 按旋律生成"
        ),
    )
    parser.add_argument(
        "--lyrics-file",
        type=Path,
        default=None,
        help="从 UTF-8 文件读取歌词",
    )
    parser.add_argument(
        "--melody",
        default=None,
        help="旋律音频或 MIDI 文件, 仅 mureka 引擎, 需要同时提供歌词",
    )
    parser.add_argument("--n", type=int, default=None, help="生成数量, 1-3, 默认 1")
    parser.add_argument(
        "--duration",
        type=int,
        default=None,
        help=(
            "目标时长(秒); ace 按模型 1-600/10-600/1-360/10-240, "
            "mureka 为 120-300 且仅 mureka-9.5"
        ),
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="随机种子, 仅 ace 引擎支持",
    )
    parser.add_argument(
        "--format",
        dest="format",
        choices=FORMATS,
        default="wav",
        help="下载格式",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="下载目录, 默认在当前目录下创建 generated",
    )
    parser.add_argument(
        "--task-id",
        default=None,
        help="续查已有任务并下载结果, 不重新提交生成",
    )
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="列出引擎模型及可用状态",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SEC,
        help="等待任务的超时秒数",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = parser.parse_args(argv)

    if args.list_models:
        if args.task_id is not None:
            print("--list-models 与 --task-id 不能同时使用", file=sys.stderr)
            return 2
        try:
            payload = list_models(args.engine)
        except AnalysisError as exc:
            print(f"查询模型失败: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"引擎: {payload.get('engine')}")
            if payload.get("service_url"):
                print(f"服务: {payload['service_url']}")
            if payload.get("current"):
                print(f"当前: {payload['current']}")
            print("模型:")
            models = payload.get("models")
            items = models if isinstance(models, list) else []
            for item in items:
                if not isinstance(item, dict):
                    continue
                flags: list[str] = []
                if item.get("current"):
                    flags.append("当前")
                installed = item.get("installed")
                if installed is True:
                    flags.append("已安装")
                elif installed is False:
                    flags.append("未安装")
                low = item.get("duration_min")
                high = item.get("duration_max")
                if low is not None and high is not None:
                    flags.append(f"{low}-{high} 秒")
                suffix = "  " + "  ".join(flags) if flags else ""
                print(f"  {item.get('model')}{suffix}")
        return 0

    if args.task_id is not None:
        conflicts = (
            (args.prompt is not None, "提示词"),
            (args.model is not None, "--model"),
            (args.styles is not None, "--styles"),
            (
                args.lyrics is not None or args.lyrics_file is not None,
                "--lyrics/--lyrics-file",
            ),
            (args.melody is not None, "--melody"),
            (args.n is not None, "--n"),
            (args.duration is not None, "--duration"),
            (args.seed is not None, "--seed"),
        )
        for provided, label in conflicts:
            if provided:
                if label.startswith("--"):
                    message = f"--task-id 与 {label} 不能同时使用"
                else:
                    message = f"--task-id 与{label}不能同时使用"
                print(message, file=sys.stderr)
                return 2

    if args.lyrics is not None and args.lyrics_file is not None:
        print("--lyrics 与 --lyrics-file 不能同时使用", file=sys.stderr)
        return 2

    styles = None
    if args.styles is not None:
        styles = [item.strip() for item in args.styles.split(",") if item.strip()]

    lyrics = args.lyrics
    if args.lyrics_file is not None:
        try:
            lyrics = args.lyrics_file.expanduser().read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            print(f"读取歌词文件失败: {exc}", file=sys.stderr)
            return 2

    output_dir = args.output if args.output is not None else Path.cwd() / "generated"

    try:
        if args.task_id is not None:
            result = resume_generation(
                args.task_id,
                output_dir=output_dir,
                engine=args.engine,
                format=args.format,
                timeout=args.timeout,
            )
        else:
            result = generate_song(
                args.prompt,
                output_dir=output_dir,
                engine=args.engine,
                model=args.model,
                lyrics=lyrics,
                styles=styles,
                n=args.n if args.n is not None else 1,
                duration=args.duration,
                seed=args.seed,
                format=args.format,
                melody=args.melody,
                timeout=args.timeout,
            )
    except AnalysisError as exc:
        print(f"生成失败: {exc}", file=sys.stderr)
        return 1

    _emit_generation_result(result, args.json)
    return 0


def _run_remix(argv: list[str]) -> int:
    from refm.application.errors import AnalysisError
    from refm.application.generation import (
        DEFAULT_TIMEOUT_SEC,
        FORMATS,
        remix_song,
    )
    from refm.engines.mureka import REMIX_MODELS

    parser = argparse.ArgumentParser(
        prog="refm remix",
        description="调用 Mureka API 对已有音频执行 Remix",
    )
    parser.add_argument(
        "source",
        help="要 Remix 的音频文件, 支持 mp3 和 m4a",
    )
    parser.add_argument(
        "--prompt",
        default=None,
        help="Remix 提示词, 最长 1024 个字符",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Remix 模型, 可选 " + ", ".join(REMIX_MODELS),
    )
    parser.add_argument("--lyrics", default=None, help="歌词文本, 可选")
    parser.add_argument(
        "--lyrics-file",
        type=Path,
        default=None,
        help="从 UTF-8 文件读取歌词",
    )
    parser.add_argument("--n", type=int, default=1, help="生成数量, 1-3")
    parser.add_argument(
        "--format",
        dest="format",
        choices=FORMATS,
        default="wav",
        help="下载格式",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="下载目录, 默认在当前目录下创建 generated",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SEC,
        help="等待任务的超时秒数",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = parser.parse_args(argv)

    if args.prompt is None or not args.prompt.strip():
        print("remix 需要 --prompt", file=sys.stderr)
        return 2
    if args.lyrics is not None and args.lyrics_file is not None:
        print("--lyrics 与 --lyrics-file 不能同时使用", file=sys.stderr)
        return 2

    lyrics = args.lyrics
    if args.lyrics_file is not None:
        try:
            lyrics = args.lyrics_file.expanduser().read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            print(f"读取歌词文件失败: {exc}", file=sys.stderr)
            return 2

    output_dir = args.output if args.output is not None else Path.cwd() / "generated"

    try:
        result = remix_song(
            args.source,
            args.prompt,
            output_dir=output_dir,
            model=args.model,
            lyrics=lyrics,
            n=args.n,
            format=args.format,
            timeout=args.timeout,
        )
    except AnalysisError as exc:
        print(f"Remix 失败: {exc}", file=sys.stderr)
        return 1

    _emit_generation_result(result, args.json)
    return 0


def _run_setup(argv: list[str]) -> int:
    from refm.engines.ace import AceError
    from refm.engines.ace_install import (
        ARCHIVE_NAME,
        default_install_dir,
        find_install,
        install_windows,
    )

    parser = argparse.ArgumentParser(
        prog="refm setup",
        description="安装 ACE Music 本地生成环境",
    )
    parser.add_argument("target", choices=("ace",), help="要安装的组件")
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="跳过确认直接安装",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = parser.parse_args(argv)

    existing = find_install()
    if existing is not None:
        if args.json:
            payload = {
                "target": args.target,
                "path": existing.path,
                "version": existing.version,
                "newly_installed": False,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"ACE Music 已安装: {existing.path}")
            if existing.version:
                print(f"版本: {existing.version}")
        return 0

    if os.name != "nt":
        print("ACE Music 自动安装目前仅支持 Windows", file=sys.stderr)
        return 1

    if not args.yes:
        if args.json:
            print("--json 安装需要同时提供 --yes", file=sys.stderr)
            return 2
        print(
            f"将下载官方安装包 {ARCHIVE_NAME}, 安装到 {default_install_dir()}"
        )
        print(
            "首次安装会执行 acemusic setup 和 acemusic download, "
            "准备 Python 环境并下载模型权重, 需要约 13 GB 以上磁盘空间和网络连接。"
        )
        try:
            answer = input("是否继续? [y/N] ").strip().lower()
        except EOFError:
            answer = ""
        if answer not in {"y", "yes"}:
            print("已取消", file=sys.stderr)
            return 1

    try:
        if args.json:
            result = install_windows(
                log=lambda message: print(message, file=sys.stderr)
            )
        else:
            result = install_windows(log=print)
    except AceError as exc:
        print(f"安装失败: {exc}", file=sys.stderr)
        return 1

    if args.json:
        payload = {
            "target": args.target,
            "path": result.path,
            "version": result.version,
            "newly_installed": result.newly_installed,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"路径: {result.path}")
        if result.version:
            print(f"版本: {result.version}")
        print("安装完成, 可直接运行 refm generate 使用 ACE Music")
    return 0


def _run_mcp(argv: list[str]) -> int:
    if argv:
        print("mcp 不接受参数", file=sys.stderr)
        return 2

    from refm.server.main import main as run_server

    run_server()
    return 0


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    args = sys.argv[1:] if argv is None else argv

    # 没有参数或显式请求帮助时，打印REFM的用法。
    if not args or args[0] in {"-h", "--help"}:
        print(USAGE)
        return 0

    # 显示版本号
    if args[0] == "version":
        print(f"refm {__version__}")
        return 0

    # 分析 BPM 和拍点
    if args[0] == "bpm":
        return _run_bpm(args[1:])

    # 分析调性
    if args[0] == "key":
        return _run_key(args[1:])

    # 分离分轨
    if args[0] == "stems":
        return _run_stems(args[1:])

    # 音频转 MIDI
    if args[0] == "midi":
        return _run_midi(args[1:])

    # 从 MIDI 提取和弦
    if args[0] == "chords":
        return _run_chords(args[1:])

    # 分析歌曲段落
    if args[0] == "structure":
        return _run_structure(args[1:])

    # 按段落标签切分音频
    if args[0] == "split":
        return _run_split(args[1:])

    # 以 stdio 启动 MCP 服务
    if args[0] == "mcp":
        return _run_mcp(args[1:])

    # 生成歌曲 (ACE Music 或 Mureka)
    if args[0] == "generate":
        return _run_generate(args[1:])

    # 对已有音频执行 Remix (Mureka)
    if args[0] == "remix":
        return _run_remix(args[1:])

    # 安装 ACE Music 本地生成环境
    if args[0] == "setup":
        return _run_setup(args[1:])

    print(f"未知命令: {args[0]}", file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
