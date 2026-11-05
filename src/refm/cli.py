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
  python -m refm.cli analyze --song <song_id|前缀> [--json] [--workspace DIR]
  python -m refm.cli analyze --last [--json] [--workspace DIR]
  python -m refm.cli songs [--json] [--workspace DIR]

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
    """音频导入命令行解析器"""
    parser = argparse.ArgumentParser(
        prog="refm import",
        description="导入本地音频, 生成歌曲数据",
    )
    parser.add_argument("path", help="音频文件路径")
    parser.add_argument("--workspace", type=Path, default=None, help="工作区目录, 默认为 .refm")
    # 控制终端是输出json格式还是文本格式, action: 将--json作为控制开关
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    return parser


def _run_import(argv: list[str]) -> int:
    args = _import_parser().parse_args(argv)

    from refm.importing import AudioImportError, import_audio, save_song_record
    from refm.library import Library, LibraryError

    try:
        record = import_audio(args.path)
    except AudioImportError as exc:
        print(f"导入音频失败: {exc}", file=sys.stderr)
        return 1

    workspace = args.workspace if args.workspace is not None else Path.cwd() / ".refm"
    record_path = workspace / "songs" / f"{record.song_id}.json"
    if not record_path.exists():
        record_path = save_song_record(record, workspace)

    try:
        library = Library(workspace)
        library.register(record, Path(args.path))
        library.save()
    except (LibraryError, OSError) as exc:
        print(f"曲库更新失败: {exc}", file=sys.stderr)
        return 1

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
    # 音频导入模块已经保存过歌曲信息, nargs="?"表示可填可不填该参数
    parser.add_argument("path", nargs="?", help="音频文件路径")
    parser.add_argument("--song", help="已导入的 song_id 或唯一前缀")
    parser.add_argument("--last", action="store_true", help="使用最近一次导入/分析的歌曲")
    parser.add_argument("--force", action="store_true", help="忽略分析缓存，强制重算")
    parser.add_argument("--workspace", type=Path, default=None, help="工作区目录, 默认为 .refm")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    return parser


def _run_analyze(argv: list[str]) -> int:
    # 调性/BPM 分析路径参数为可选项, 可能存在 error, 因此保存 parser 变量
    parser = _analyze_parser()
    args = parser.parse_args(argv)

    from refm.analysis import (
        AnalysisError,
        analyze_harmony,
        harmony_path,
        load_cached_harmony,
        save_harmony,
    )
    from refm.importing import AudioImportError
    from refm.library import Library, LibraryError

    workspace = args.workspace if args.workspace is not None else Path.cwd() / ".refm"

    try:
        library = Library(workspace)
        if args.song:
            record = library.get(args.song)
            source = "song"
        elif args.last:
            record = library.last()
            source = "last"
        elif args.path:
            record, source = library.resolve(args.path)
        else:
            parser.error("需要音频路径、--song 或 --last")
            return 2
    except (AudioImportError, LibraryError, OSError) as exc:
        print(f"分析失败: {exc}", file=sys.stderr)
        return 1

    analysis_path = harmony_path(workspace, record.song_id)
    cached = (
        None
        if args.force
        else load_cached_harmony(analysis_path, record.sha256, sample_rate=22050)
    )

    if cached is not None:
        result = cached
        cache_status = "hit"
    else:
        try:
            result = analyze_harmony(
                record.path,
                cache_dir=workspace / "cache",
                cache_key=record.sha256,
            )
        except AnalysisError as exc:
            print(f"分析失败: {exc}", file=sys.stderr)
            return 1
        save_harmony(
            result,
            record.song_id,
            Path(record.path),
            workspace,
            sha256=record.sha256,
            sample_rate=22050,
        )
        cache_status = "miss"

    library.mark_used(record.song_id)
    library.save()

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
            "source": source,
            "analysis_cache": cache_status,
            "analysis_path": str(analysis_path),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        source_text = {
            "cached": "曲库命中，未重新导入",
            "imported": "新导入",
            "song": "按 song_id",
            "last": "最近一首",
        }.get(source, source)
        print(f"歌曲: {record.path}")
        print(f"song_id: {record.song_id}")
        print(f"来源: {source_text}")
        print(f"BPM: {result.bpm:.2f}")
        print(f"拍点: {result.beat_count}")
        print(f"调性: {result.tonic} {result.mode}（置信度 {result.confidence:.2f}）")
        print(f"静音偏移: {result.trim_offset_sec:.3f} 秒")
        print(f"分析缓存: {'命中' if cache_status == 'hit' else '重算'}")
        print(f"分析记录: {analysis_path}")
    return 0


def _songs_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="refm songs",
        description="查看本地曲库。",
    )
    parser.add_argument("--workspace", type=Path, default=None, help="工作区目录, 默认为 .refm")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    parser.add_argument("--limit", type=int, default=20, help="最多显示多少首")
    return parser


def _run_songs(argv: list[str]) -> int:
    args = _songs_parser().parse_args(argv)

    from refm.library import Library, LibraryError

    workspace = args.workspace if args.workspace is not None else Path.cwd() / ".refm"

    try:
        rows = Library(workspace).list_songs(limit=args.limit)
    except LibraryError as exc:
        print(f"读取曲库失败: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0

    if not rows:
        print("曲库为空")
        return 0

    for row in rows:
        duration = f"{row['duration_sec']:.2f}s" if row["duration_sec"] is not None else "?"
        sample_rate = f"{row['sample_rate']}Hz" if row["sample_rate"] is not None else "?"
        missing = " [文件不存在]" if row["missing"] else ""
        print(f"{row['song_id']}  {row['display_name']}  {duration}  {sample_rate}{missing}")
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

    # 查看本地曲库。
    if args[0] == "songs":
        return _run_songs(args[1:])

    print(f"未知命令: {args[0]}", file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
