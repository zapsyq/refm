"""本地曲库索引：路径 -> 歌曲 -> 内容哈希。

用户用路径引用歌曲；内部用 SHA-256 做身份和缓存键。
索引文件是 <workspace>/library.json，歌曲记录仍在 <workspace>/songs/。
"""

from __future__ import annotations

import json
import os
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from refm.importing import (
    AudioImportError,
    SongRecord,
    import_audio,
    load_song_record,
    save_song_record,
)

LIBRARY_VERSION = 1


class LibraryError(Exception):
    """曲库操作失败。"""


class Library:
    """路径索引 + 最近使用记录。"""

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace
        self.path = workspace / "library.json"
        self.last_song: str | None = None
        # 规范化路径 -> {song_id, path, size_bytes, mtime_ns}
        self.paths: dict[str, dict[str, Any]] = {}
        # song_id -> {display_name, paths, last_used}
        self.songs: dict[str, dict[str, Any]] = {}
        self._load()

    # ---------- 持久化 ----------

    def _load(self) -> None:
        if not self.path.exists():
            self._rebuild_from_records()
            return

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise LibraryError(f"曲库文件损坏: {self.path}") from exc

        if data.get("version") != LIBRARY_VERSION:
            raise LibraryError(f"不支持的曲库版本: {data.get('version')}")

        self.last_song = data.get("last_song")
        self.paths = dict(data.get("paths", {}))
        self.songs = dict(data.get("songs", {}))

    def _rebuild_from_records(self) -> None:
        """从已有的 songs/*.json 重建索引，兼容没有 library.json 的旧数据。"""
        songs_dir = self.workspace / "songs"
        if not songs_dir.exists():
            return

        newest: tuple[float, str] | None = None
        for record_path in sorted(songs_dir.glob("*.json")):
            try:
                record = load_song_record(self.workspace, record_path.stem)
            except AudioImportError:
                continue

            try:
                last_used = datetime.fromtimestamp(
                    record_path.stat().st_mtime,
                    tz=timezone.utc,
                ).isoformat()
            except OSError:
                last_used = ""

            self.songs[record.song_id] = {
                "display_name": Path(record.path).stem or record.song_id,
                "paths": [record.path],
                "last_used": last_used,
            }

            audio_path = Path(record.path)
            try:
                stat = audio_path.stat()
            except OSError:
                continue

            self.paths[self._normalize(audio_path)] = {
                "song_id": record.song_id,
                "path": record.path,
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
            }

            mtime = record_path.stat().st_mtime
            if newest is None or mtime > newest[0]:
                newest = (mtime, record.song_id)

        if newest is not None:
            self.last_song = newest[1]

    def save(self) -> None:
        self.workspace.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": LIBRARY_VERSION,
            "last_song": self.last_song,
            "paths": self.paths,
            "songs": self.songs,
        }
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        tmp.replace(self.path)

    # ---------- 路径与查询 ----------

    @staticmethod
    def _normalize(path: Path) -> str:
        """Windows 下大小写不敏感；统一成绝对路径做索引键。"""
        return os.path.normcase(str(path.expanduser().resolve()))

    @staticmethod
    def _signature(path: Path) -> tuple[int, int]:
        stat = path.stat()
        return stat.st_size, stat.st_mtime_ns

    def register(self, record: SongRecord, path: Path) -> None:
        """把已导入的歌曲挂到路径索引上。"""
        audio_path = path.expanduser().resolve()
        size, mtime_ns = self._signature(audio_path)
        self._bind_path(audio_path, record, size, mtime_ns)
        self.mark_used(record.song_id)

    def resolve(self, path: str | Path) -> tuple[SongRecord, str]:
        """解析路径，返回 (歌曲记录, 'cached' 或 'imported')。

        - 路径命中且大小/修改时间没变：直接复用，不重新哈希；
        - 变了：重新导入；
        - 新路径但内容哈希已在曲库：只加路径别名，不重复建歌。
        """
        audio_path = Path(path).expanduser()
        if not audio_path.exists():
            raise LibraryError(f"文件不存在: {audio_path}")
        if not audio_path.is_file():
            raise LibraryError(f"非文件: {audio_path}")

        audio_path = audio_path.resolve()
        key = self._normalize(audio_path)
        size, mtime_ns = self._signature(audio_path)
        entry = self.paths.get(key)

        if entry is not None:
            if entry.get("size_bytes") == size and entry.get("mtime_ns") == mtime_ns:
                try:
                    record = load_song_record(self.workspace, entry["song_id"])
                    # 用调用方给的路径分析，而不是记录里可能过期的路径。
                    record = replace(record, path=str(audio_path))
                    self.mark_used(record.song_id)
                    return record, "cached"
                except AudioImportError:
                    # 索引还在但记录文件丢了，重新导入补回来。
                    pass

        record = import_audio(audio_path)
        is_new = record.song_id not in self.songs
        record_path = self.workspace / "songs" / f"{record.song_id}.json"
        if is_new or not record_path.exists():
            save_song_record(record, self.workspace)
        self._bind_path(audio_path, record, size, mtime_ns)
        self.mark_used(record.song_id)
        return record, "imported" if is_new else "cached"

    def get(self, reference: str) -> SongRecord:
        """按完整 song_id 或唯一前缀查找。"""
        reference = reference.strip()
        if not reference:
            raise LibraryError("song_id 不能为空")

        if reference in self.songs:
            song_id = reference
        else:
            matches = sorted(song_id for song_id in self.songs if song_id.startswith(reference))
            if len(matches) == 1:
                song_id = matches[0]
            elif not matches:
                raise LibraryError(f"找不到歌曲: {reference}")
            else:
                raise LibraryError(
                    "歌曲前缀不唯一: " + reference + " -> " + ", ".join(matches[:5])
                )

        try:
            record = load_song_record(self.workspace, song_id)
        except AudioImportError as exc:
            raise LibraryError(f"歌曲记录损坏: {song_id}") from exc
        record = self._with_existing_path(record)
        self.mark_used(song_id)
        return record

    def last(self) -> SongRecord:
        """最近一次使用（导入/分析）的歌曲。"""
        song_id = self.last_song
        if song_id is None or song_id not in self.songs:
            if not self.songs:
                raise LibraryError("曲库为空，请先 import 或 analyze 一首歌")
            song_id = max(
                self.songs,
                key=lambda item: self.songs[item].get("last_used", ""),
            )

        try:
            record = load_song_record(self.workspace, song_id)
        except AudioImportError as exc:
            raise LibraryError(f"最近歌曲记录损坏: {song_id}") from exc
        record = self._with_existing_path(record)
        self.mark_used(song_id)
        return record

    def list_songs(self, limit: int = 20) -> list[dict[str, Any]]:
        """按最近使用时间倒序列出歌曲。"""
        rows: list[dict[str, Any]] = []
        for song_id, entry in self.songs.items():
            record: SongRecord | None = None
            try:
                record = load_song_record(self.workspace, song_id)
            except AudioImportError:
                pass

            paths = entry.get("paths", [])
            candidates: list[str] = []
            if record is not None:
                candidates.append(record.path)
            candidates.extend(paths)
            existing = next(
                (item for item in candidates if item and Path(item).exists()),
                None,
            )
            path = existing or (candidates[0] if candidates else "")
            rows.append(
                {
                    "song_id": song_id,
                    "display_name": entry.get("display_name")
                    or (Path(path).stem if path else song_id),
                    "path": path,
                    "duration_sec": record.duration_sec if record is not None else None,
                    "sample_rate": record.sample_rate if record is not None else None,
                    "last_used": entry.get("last_used", ""),
                    "missing": bool(path) and not Path(path).exists(),
                }
            )

        rows.sort(key=lambda row: row["last_used"], reverse=True)
        return rows[:limit]

    # ---------- 内部 ----------

    def _bind_path(
        self,
        audio_path: Path,
        record: SongRecord,
        size: int,
        mtime_ns: int,
    ) -> None:
        resolved = str(audio_path)

        # 同一个路径只能指向一首歌；文件内容变了，旧歌要丢掉这个别名。
        for other_id, other in self.songs.items():
            if other_id == record.song_id:
                continue
            other_paths = other.get("paths", [])
            if resolved in other_paths:
                other_paths.remove(resolved)

        self.paths[self._normalize(audio_path)] = {
            "song_id": record.song_id,
            "path": resolved,
            "size_bytes": size,
            "mtime_ns": mtime_ns,
        }

        song = self.songs.setdefault(
            record.song_id,
            {
                "display_name": audio_path.stem,
                "paths": [],
                "last_used": "",
            },
        )
        song_paths = song.setdefault("paths", [])
        if resolved not in song_paths:
            song_paths.append(resolved)
        if not song.get("display_name"):
            song["display_name"] = audio_path.stem

    def _with_existing_path(self, record: SongRecord) -> SongRecord:
        """记录里的路径可能过期；优先返回一个真实存在的路径别名。"""
        if Path(record.path).exists():
            return record

        entry = self.songs.get(record.song_id, {})
        for candidate in entry.get("paths", []):
            if candidate and Path(candidate).exists():
                return replace(record, path=candidate)
        return record

    def mark_used(self, song_id: str) -> None:
        """更新最近使用时间。"""
        self.last_song = song_id
        song = self.songs.get(song_id)
        if song is not None:
            song["last_used"] = datetime.now(timezone.utc).isoformat()
