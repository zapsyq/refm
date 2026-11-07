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
from refm.domain.bpm import BpmResult
from refm.domain.key import KeyResult
from refm.domain.song import SongRecord
from refm.domain.stems import StemResult

USAGE = """REFM - Reverse Engineering For Music

用法:
  python -m refm.cli version
  python -m refm.cli bpm <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
  python -m refm.cli key <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
  python -m refm.cli stems <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]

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


def _tool_parser(prog: str, description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=prog, description=description)
    parser.add_argument("path", help="音频文件路径")
    parser.add_argument("--workspace", type=Path, default=None, help="工作区目录, 默认为 .refm")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    return parser


def _save_result(
    kind: str,
    result: BpmResult | KeyResult,
    record: SongRecord,
    workspace: Path,
) -> Path:
    """结果写入 <workspace>/analysis/<song_id>-<kind>.json"""
    analysis_dir = workspace / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    output_path = analysis_dir / f"{record.song_id}-{kind}.json"
    payload = {
        "song_id": record.song_id,
        "path": record.path,
        "sha256": record.sha256,
        "sample_rate": 22050,
        **asdict(result),
    }
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output_path


def _save_stems_result(
    result: StemResult,
    record: SongRecord,
    workspace: Path,
) -> Path:
    """结果写入 <workspace>/analysis/<song_id>-stems.json"""
    analysis_dir = workspace / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    output_path = analysis_dir / f"{record.song_id}-stems.json"
    payload = {
        "song_id": record.song_id,
        "path": record.path,
        "sha256": record.sha256,
        "model": result.model,
        "stems": result.stems,
    }
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output_path


def _run_bpm(argv: list[str]) -> int:
    args = _tool_parser("refm bpm", "分析音频的 BPM 和拍点").parse_args(argv)

    from refm.application.errors import AnalysisError, AudioImportError
    from refm.application.bpm import estimate_bpm
    from refm.application.importing import import_audio

    workspace = args.workspace if args.workspace is not None else Path.cwd() / ".refm"

    try:
        record = import_audio(args.path)
        result = estimate_bpm(record.path)
    except (AudioImportError, AnalysisError) as exc:
        print(f"分析失败: {exc}", file=sys.stderr)
        return 1

    result_path = _save_result("bpm", result, record, workspace)

    if args.json:
        payload = {
            "song_id": record.song_id,
            "path": record.path,
            "bpm": result.bpm,
            "beat_count": result.beat_count,
            "beats": result.beats,
            "result_path": str(result_path),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"歌曲: {record.path}")
        print(f"BPM: {result.bpm:.2f}")
        print(f"拍点: {result.beat_count}")
        print(f"结果: {result_path}")
    return 0


def _run_key(argv: list[str]) -> int:
    args = _tool_parser("refm key", "分析音频的调性").parse_args(argv)

    from refm.application.errors import AnalysisError, AudioImportError
    from refm.application.importing import import_audio
    from refm.application.key import estimate_key

    workspace = args.workspace if args.workspace is not None else Path.cwd() / ".refm"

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
            "tonic": result.tonic,
            "mode": result.mode,
            "confidence": result.confidence,
            "result_path": str(result_path),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"歌曲: {record.path}")
        print(f"调性: {result.tonic} {result.mode}（置信度 {result.confidence:.2f}）")
        print(f"结果: {result_path}")
    return 0


def _run_stems(argv: list[str]) -> int:
    args = _tool_parser("refm stems", "分离音频的四条分轨").parse_args(argv)

    from refm.application.errors import AnalysisError, AudioImportError
    from refm.application.importing import import_audio
    from refm.application.stems import separate_stems

    workspace = args.workspace if args.workspace is not None else Path.cwd() / ".refm"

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

    print(f"未知命令: {args[0]}", file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
