"""Windows 平台 ACE Music 安装"""

from __future__ import annotations

import hashlib
import os
import secrets
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from refm import __version__
from refm.engines.ace import INSTALL_DIR_ENV, AceError, find_cli

REPOSITORY = "ACE-Music/ACE-Music-V1-Flash"
RELEASE_BASE_ENV = "ACEMUSIC_RELEASE_BASE_URL"
DEFAULT_RELEASE_BASE = (
    f"https://github.com/{REPOSITORY}/releases/latest/download"
)
ARCHIVE_NAME = "acemusic-windows-amd64.zip"
EXECUTABLE_NAME = "acemusic.exe"
PREVIOUS_NAME = "acemusic.previous.exe"
MAX_ARCHIVE_BYTES = 100 * 1024 * 1024
MAX_EXECUTABLE_BYTES = 200 * 1024 * 1024
MAX_CHECKSUM_BYTES = 4096
DOWNLOAD_TIMEOUT_SEC = 300.0
VERSION_TIMEOUT_SEC = 30.0
CHUNK_SIZE = 64 * 1024


@dataclass(frozen=True)
class AceSetupResult:
    """ACE Music 安装检查结果"""

    path: str
    version: str
    newly_installed: bool


def default_install_dir() -> Path:
    """默认安装目录, 与官方安装脚本一致"""
    override = os.environ.get(INSTALL_DIR_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".local" / "bin"


def _creationflags() -> int:
    """Windows 下隐藏子进程控制台窗口"""
    if os.name != "nt":
        return 0
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _read_version(cli: str) -> str:
    """读取 acemusic 版本, 失败返回空字符串"""
    try:
        result = subprocess.run(
            [cli, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=VERSION_TIMEOUT_SEC,
            creationflags=_creationflags(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if result.returncode != 0:
        return ""
    output = (result.stdout or result.stderr or "").strip()
    return output.splitlines()[0] if output else "unknown"


def find_install() -> AceSetupResult | None:
    """查找已安装的 acemusic"""
    cli = find_cli()
    if cli is None:
        return None
    return AceSetupResult(path=cli, version=_read_version(cli), newly_installed=False)


def _download(url: str, target: Path, limit: int) -> None:
    """下载文件并检查大小上限"""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": f"refm/{__version__}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SEC) as response:
            length = response.headers.get("Content-Length")
            if length and length.isdigit() and int(length) > limit:
                raise AceError(f"文件超过大小限制: {url}")
            total = 0
            with target.open("wb") as handle:
                while True:
                    chunk = response.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > limit:
                        raise AceError(f"文件超过大小限制: {url}")
                    handle.write(chunk)
    except urllib.error.HTTPError as exc:
        raise AceError(f"下载失败, HTTP {exc.code}: {url}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AceError(f"下载失败: {exc}") from exc


def _read_checksum(path: Path) -> str:
    """读取 .sha256 文件中的摘要"""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise AceError(f"读取校验文件失败: {exc}") from exc
    parts = text.split()
    if not parts or len(parts[0]) != 64 or any(
        char not in "0123456789abcdefABCDEF" for char in parts[0]
    ):
        raise AceError("安装包校验文件格式无效")
    return parts[0].lower()


def _sha256(path: Path) -> str:
    """计算文件 SHA-256"""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extract_executable(archive: Path, target: Path) -> None:
    """只从 zip 中取出 acemusic.exe"""
    try:
        with zipfile.ZipFile(archive) as bundle:
            entry = next(
                (
                    item
                    for item in bundle.infolist()
                    if item.filename == EXECUTABLE_NAME
                ),
                None,
            )
            if entry is None:
                raise AceError(f"安装包中缺少 {EXECUTABLE_NAME}")
            if entry.file_size > MAX_EXECUTABLE_BYTES:
                raise AceError(f"{EXECUTABLE_NAME} 超过大小限制")
            with bundle.open(entry) as source, target.open("wb") as handle:
                shutil.copyfileobj(source, handle, CHUNK_SIZE)
    except zipfile.BadZipFile as exc:
        raise AceError(f"安装包不是有效的 zip 文件: {exc}") from exc
    except OSError as exc:
        raise AceError(f"解压安装包失败: {exc}") from exc


def _install_executable(temp: Path, destination: Path) -> None:
    """原子替换可执行文件, 保留上一个版本"""
    previous = destination.parent / PREVIOUS_NAME
    replaced = False
    try:
        if destination.exists():
            if previous.exists():
                previous.unlink()
            os.replace(destination, previous)
            replaced = True
        os.replace(temp, destination)
    except OSError as exc:
        if replaced and previous.exists() and not destination.exists():
            try:
                os.replace(previous, destination)
            except OSError:
                pass
        raise AceError(f"安装 {EXECUTABLE_NAME} 失败: {exc}") from exc


def _run_runtime_command(cli: Path, action: str) -> None:
    """执行 acemusic setup 或 download"""
    try:
        result = subprocess.run([str(cli), action])
    except OSError as exc:
        raise AceError(f"运行 acemusic {action} 失败: {exc}") from exc
    if result.returncode != 0:
        raise AceError(
            f"acemusic {action} 失败 (退出码 {result.returncode}); "
            f"可运行 \"{cli}\" {action} 重试"
        )


def install_windows(
    *,
    log: Callable[[str], None] = print,
) -> AceSetupResult:
    """在 Windows 上安装官方 ACE Music CLI、Python 环境和模型权重"""
    if os.name != "nt":
        raise AceError("自动安装目前仅支持 Windows")

    existing = find_install()
    if existing is not None:
        return existing

    prefix = default_install_dir()
    try:
        prefix.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise AceError(f"创建安装目录失败: {exc}") from exc
    destination = prefix / EXECUTABLE_NAME

    release_base = (
        os.environ.get(RELEASE_BASE_ENV, "").strip() or DEFAULT_RELEASE_BASE
    ).rstrip("/")

    with tempfile.TemporaryDirectory(prefix="refm-ace-install-") as temp_dir:
        work = Path(temp_dir)
        archive = work / ARCHIVE_NAME
        checksum_path = work / f"{ARCHIVE_NAME}.sha256"

        log(f"下载 {ARCHIVE_NAME}...")
        _download(f"{release_base}/{ARCHIVE_NAME}", archive, MAX_ARCHIVE_BYTES)
        _download(
            f"{release_base}/{ARCHIVE_NAME}.sha256",
            checksum_path,
            MAX_CHECKSUM_BYTES,
        )
        expected = _read_checksum(checksum_path)
        if _sha256(archive) != expected:
            raise AceError("ACE Music 安装包 SHA-256 校验失败")

        temp_exe = prefix / f".acemusic.{secrets.token_hex(6)}.exe"
        try:
            _extract_executable(archive, temp_exe)
            version = _read_version(str(temp_exe))
            if not version:
                raise AceError("下载的 acemusic.exe 无法运行")
            _install_executable(temp_exe, destination)
        finally:
            temp_exe.unlink(missing_ok=True)

    log(f"已安装 {destination}")
    log("准备 Python 环境 (acemusic setup)...")
    _run_runtime_command(destination, "setup")
    log("下载模型权重 (acemusic download)...")
    _run_runtime_command(destination, "download")
    return AceSetupResult(
        path=str(destination),
        version=version,
        newly_installed=True,
    )