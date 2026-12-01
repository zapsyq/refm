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
from refm.application.workspace import resolve_workspace
from refm.domain.bpm import BpmResult
from refm.domain.key import KeyResult
from refm.domain.midi import MidiResult
from refm.domain.song import SongRecord
from refm.domain.stems import StemResult
from refm.domain.structure import StructureResult

USAGE = """REFM - Reverse Engineering For Music

用法:
  python -m refm.cli version
  python -m refm.cli bpm <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
      [--engine librosa|muscriptor]
  python -m refm.cli key <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
  python -m refm.cli stems <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
  python -m refm.cli midi <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
      [--engine basic-pitch|muscriptor] [--model PATH] [--bpm N]
  python -m refm.cli chords <song.mid> [--json] [--workspace DIR] [--bpm N]
  python -m refm.cli structure <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
  python -m refm.cli split <song.wav|song.mp3|song.m4a|song.flac> --label LABEL [--json]
      [--workspace DIR]
  python -m refm.cli mcp

"""


def _configure_utf8() -> None:
    """设置 Windows 终端编码格式为 UTF-8 防止中文乱码。"""
    if sys.platform == "win32":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleOutputCP(65001)
            kernel32.SetConsoleCP(65001)
        except Exception:
            # 某些终端没有真正的控制台句柄，忽略即可
            pass

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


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
        help="工作区目录, 默认为用户数据目录",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    return parser


def _workspace(args: argparse.Namespace) -> Path:
    """解析工作区目录"""
    return resolve_workspace(args.workspace)


def _save_result(
    kind: str,
    result: BpmResult | KeyResult,
    record: SongRecord,
    workspace: Path,
) -> Path:
    """结果写入 <workspace>/analysis/<song_id>-<kind>.json"""
    fields = {
        **asdict(result),
        "sample_rate": 22050,
    }
    return save_analysis(kind, fields, record, workspace)


def _save_stems_result(
    result: StemResult,
    record: SongRecord,
    workspace: Path,
) -> Path:
    """结果写入 <workspace>/analysis/<song_id>-stems.json"""
    fields = {
        "model": result.model,
        "stems": result.stems,
    }
    return save_analysis("stems", fields, record, workspace)


def _save_midi_result(
    result: MidiResult,
    record: SongRecord,
    workspace: Path,
) -> Path:
    """结果写入 <workspace>/analysis/<song_id>-midi.json"""
    fields = {
        "model": result.model,
        "midi_path": result.midi_path,
        "note_count": result.note_count,
    }
    return save_analysis("midi", fields, record, workspace)


def _save_structure_result(
    result: StructureResult,
    record: SongRecord,
    workspace: Path,
) -> Path:
    """结果写入 <workspace>/analysis/<song_id>-structure.json"""
    fields = {
        "model": result.model,
        "sections": [asdict(section) for section in result.sections],
    }
    return save_analysis("structure", fields, record, workspace)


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

    workspace = _workspace(args)

    try:
        record = import_audio(args.path)
        result = estimate_bpm(
            record.path,
            engine=args.engine,
            workspace=workspace,
            song_id=record.song_id,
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
    result_path = save_analysis("bpm", fields, record, workspace)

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

    workspace = _workspace(args)

    try:
        record = import_audio(args.path)
        result = estimate_key(record.path)
    except (AudioImportError, AnalysisError) as exc:
        print(f"分析失败: {exc}", file=sys.stderr)
        return 1

    result_path = _save_result("key", result, record, workspace)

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
    args = _tool_parser("refm stems", "分离音频的四条分轨").parse_args(argv)

    from refm.application.errors import AnalysisError, AudioImportError
    from refm.application.importing import import_audio
    from refm.application.stems import separate_stems

    workspace = _workspace(args)

    try:
        record = import_audio(args.path)
        result = separate_stems(record.path, record.song_id, workspace)
    except (AudioImportError, AnalysisError) as exc:
        print(f"分轨失败: {exc}", file=sys.stderr)
        return 1

    result_path = _save_stems_result(result, record, workspace)

    if args.json:
        payload = {
            "song_id": record.song_id,
            "path": record.path,
            "model": result.model,
            "stems": result.stems,
            "result_path": str(result_path),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"歌曲: {record.path}")
        print(f"模型: {result.model}")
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

    workspace = _workspace(args)

    try:
        record = import_audio(args.path)
        result = transcribe_audio(
            record.path,
            record.song_id,
            workspace,
            engine=args.engine,
            model=args.model,
            bpm=args.bpm,
        )
    except (AudioImportError, AnalysisError) as exc:
        print(f"转谱失败: {exc}", file=sys.stderr)
        return 1

    result_path = _save_midi_result(result, record, workspace)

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

    workspace = _workspace(args)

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

    workspace = _workspace(args)

    try:
        record = import_audio(args.path)
        result = analyze_structure(record.path, record.song_id, workspace)
    except (AudioImportError, AnalysisError) as exc:
        print(f"段落分析失败: {exc}", file=sys.stderr)
        return 1

    result_path = _save_structure_result(result, record, workspace)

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


def _run_split(argv: list[str]) -> int:
    parser = _tool_parser("refm split", "按段落标签切分音频")
    parser.add_argument(
        "--label",
        required=True,
        help="要切分的段落标签, 如 chorus",
    )
    parser.add_argument(
        "--stem",
        default=None,
        help="切指定分轨, 如 other",
    )
    args = parser.parse_args(argv)

    from refm.application.errors import AnalysisError, AudioImportError
    from refm.application.importing import import_audio
    from refm.application.split import split_sections

    workspace = _workspace(args)
    try:
        record = import_audio(args.path)
        result = split_sections(
            record.path,
            record.song_id,
            workspace,
            args.label,
            stem=args.stem,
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
