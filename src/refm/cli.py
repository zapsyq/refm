"""
REFM 命令行入口
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from refm import __version__

USAGE = """REFM - Reverse Engineering For Music

用法:
  python -m refm.cli version
  python -m refm.cli import <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
  python -m refm.cli analyze <song.wav|song.mp3|song.m4a|song.flac> [--json] [--workspace DIR]
  python -m refm.cli analyze --song <song_id> [--json] [--workspace DIR]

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


def _import_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="refm import",
        description="导入本地音频, 生成歌曲数据",
    )
    parser.add_argument("path", help="WAV 文件路径")
    parser.add_argument("--workspace", type=Path, default=None, help="工作目录，默认 .refm")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    return parser


def _run_import(argv: list[str]) -> int:
    args = _import_parser().parse_args(argv)

    from refm.importing import AudioImportError, import_audio, save_song_record

    try:
        record = import_audio(args.path)
    except AudioImportError as exc:
        print(f"导入失败: {exc}", file=sys.stderr)
        return 1

    workspace = args.workspace if args.workspace is not None else Path.cwd() / ".refm"
    record_path = save_song_record(record, workspace)

    if args.json:
        payload = {**record.to_dict(), "record_path": str(record_path)}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        bits = f"{record.bits_per_sample} bit" if record.bits_per_sample is not None else "未知（压缩格式）"
        frames = str(record.frames) if record.frames is not None else "未知（压缩格式）"
        print(f"歌曲: {record.path}")
        print(f"song_id: {record.song_id}")
        print(f"格式: {record.format}")
        print(f"时长: {record.duration_sec:.2f} 秒")
        print(f"采样率: {record.sample_rate} Hz")
        print(f"声道: {record.channels}")
        print(f"位深: {bits}")
        print(f"帧数: {frames}")
        print(f"记录: {record_path}")
    return 0


def _analyze_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="refm analyze",
        description="分析 BPM 和调性。",
    )
    parser.add_argument("path", nargs="?", help="音频文件路径")
    parser.add_argument("--song", help="已导入的 song_id")
    parser.add_argument("--workspace", type=Path, default=None, help="工作目录，默认 .refm")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    return parser


def _run_analyze(argv: list[str]) -> int:
    parser = _analyze_parser()
    args = parser.parse_args(argv)

    from refm.analysis import AnalysisError, analyze_harmony, save_harmony
    from refm.importing import (
        AudioImportError,
        import_audio,
        load_song_record,
        save_song_record,
    )

    workspace = args.workspace if args.workspace is not None else Path.cwd() / ".refm"

    try:
        if args.song:
            record = load_song_record(workspace, args.song)
        elif args.path:
            record = import_audio(args.path)
            save_song_record(record, workspace)
        else:
            parser.error("需要音频路径或 --song")
            return 2

        result = analyze_harmony(record.path)
    except (AudioImportError, AnalysisError) as exc:
        print(f"分析失败: {exc}", file=sys.stderr)
        return 1

    analysis_path = save_harmony(result, record.song_id, Path(record.path), workspace)

    if args.json:
        payload = {
            "song_id": record.song_id,
            "path": record.path,
            "bpm": result.bpm,
            "beat_count": result.beat_count,
            "tonic": result.tonic,
            "mode": result.mode,
            "confidence": result.confidence,
            "duration_sec": result.duration_sec,
            "trim_offset_sec": result.trim_offset_sec,
            "analysis_path": str(analysis_path),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"歌曲: {record.path}")
        print(f"song_id: {record.song_id}")
        print(f"BPM: {result.bpm:.2f}")
        print(f"拍点: {result.beat_count}")
        print(f"调性: {result.tonic} {result.mode}（置信度 {result.confidence:.2f}）")
        print(f"静音偏移: {result.trim_offset_sec:.3f} 秒")
        print(f"分析记录: {analysis_path}")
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

    # 导入本地音频，生成歌曲身份记录。
    if args[0] == "import":
        return _run_import(args[1:])

    # 分析 BPM 和调性。
    if args[0] == "analyze":
        return _run_analyze(args[1:])

    print(f"未知命令: {args[0]}", file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
