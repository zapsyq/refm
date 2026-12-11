"""
REFM 命令行入口
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from refm import __version__
from refm.application.analysis import save_analysis
from refm.application.workspace import prepare_project, resolve_workspace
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

    print(f"未知命令: {args[0]}", file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
