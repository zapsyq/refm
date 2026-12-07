"""歌曲项目目录"""

from __future__ import annotations

from dataclasses import asdict
import json
import os
from pathlib import Path
import shutil

from refm.application.errors import AnalysisError
from refm.domain.song import SongRecord

PROJECT_FILE = "project.json"


def find_project(path: str | Path) -> Path | None:
    """从文件路径向上查找 project.json"""
    current = Path(path).expanduser().resolve()
    if current.is_file():
        current = current.parent

    for folder in (current, *current.parents):
        # 查找是否存在PROJECT_FILE文件(顶层文件)
        if (folder / PROJECT_FILE).is_file():
            return folder
    return None


def resolve_workspace(workspace: str | Path | None, source: str | Path) -> Path:
    """解析项目目录, 优先级从高到低:

    1. 显式传入的 workspace;
    2. 输入文件所在的项目 (向上查找 project.json);
    3. 环境变量 REFM_WORKSPACE 下的歌名目录;
    4. 当前目录下的歌名目录。

    歌名取自输入文件名, 不含扩展名。
    """
    if workspace is not None:
        return Path(workspace).expanduser().resolve()

    project = find_project(source)
    if project is not None:
        return project

    root = os.environ.get("REFM_WORKSPACE")
    if root:
        return (Path(root).expanduser() / Path(source).stem).resolve()

    return (Path.cwd() / Path(source).stem).resolve()


def prepare_project(workspace: str | Path | None, record: SongRecord) -> Path:
    """解析项目目录, 创建 project.json, 并把原曲复制进项目"""
    project = resolve_workspace(workspace, record.path)
    project.mkdir(parents=True, exist_ok=True)

    meta_path = project / PROJECT_FILE
    source = Path(record.path).expanduser().resolve()
    inside = project in source.parents

    if meta_path.is_file():
        meta = _load_meta(meta_path)
        if not inside and meta.get("sha256") != record.sha256:
            raise AnalysisError("该目录已属于另一首歌, 请更换 workspace")
        return project

    meta = {**asdict(record), "title": source.stem}
    if not inside:
        destination = project / source.name
        if not destination.exists():
            shutil.copy2(source, destination)
        # 项目内副本才是交付物, 记录副本路径
        meta["path"] = str(destination)

    meta_path.write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return project


def read_project(workspace: Path) -> dict:
    """读取项目信息, 不存在则报错"""
    meta_path = workspace / PROJECT_FILE
    if not meta_path.is_file():
        raise AnalysisError("未找到项目信息, 请重新开始分析")
    return _load_meta(meta_path)


def _load_meta(path: Path) -> dict:
    """读取 project.json"""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AnalysisError(f"读取项目信息失败: {exc}") from exc

    if not isinstance(payload, dict):
        raise AnalysisError("项目信息格式无效")
    return payload
