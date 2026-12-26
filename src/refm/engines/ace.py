"""基于 ACE Music 本地服务的歌曲生成"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from refm import __version__
from refm.domain.generation import GeneratedSong, GenerationRequest
from refm.engines.generation import EngineOutput, EngineSupport, GenerationError

NAME = "ace"
MODEL = "ace-music-v1-flash"
# refm 对外使用的模型名称
MODELS = ("ace-music-v1-flash", "ace-step-1.5", "yue2", "ace-step-1.0")
# ace music 内部 api 将 ace-music-v1-flash 命名为 flash
MODEL_TO_LAUNCH = {
    "ace-music-v1-flash": "flash",
    "ace-step-1.5": "ace-step-1.5",
    "yue2": "yue2",
    "ace-step-1.0": "ace-step-1.0",
}
LAUNCH_TO_MODEL = {value: key for key, value in MODEL_TO_LAUNCH.items()}
DURATION_RANGES = {
    "ace-music-v1-flash": (1, 600),
    "ace-step-1.5": (10, 600),
    "yue2": (1, 360),
    "ace-step-1.0": (10, 240),
}
STEP15_DEFAULT = ("4B", "xl-sft", "official")
# ACE Music 服务端口范围
PORT_RANGE = range(23765, 23785)
# 默认 ACE Music 服务地址
URL_ENV = "ACEMUSIC_URL"
CLI_ENV = "ACEMUSIC_BIN"
INSTALL_DIR_ENV = "ACEMUSIC_INSTALL_DIR"
# 多平台可执行文件名区分, nt为windows内核名称
CLI_NAME = "acemusic.exe" if os.name == "nt" else "acemusic"
# 请求超时时间
REQUEST_TIMEOUT_SEC = 30.0
# 下载超时时间
DOWNLOAD_TIMEOUT_SEC = 300.0
# 探针超时时间
PROBE_TIMEOUT_SEC = 1.0
# 服务启动超时时间
START_TIMEOUT_SEC = 900.0
# 服务停止超时时间
STOP_TIMEOUT_SEC = 60.0
# 模型下载与安装超时时间
INSTALL_TIMEOUT_SEC = 3600.0
# 错误信息截断长度
MAX_DETAIL = 2000
# 事件分页大小
EVENTS_PAGE_SIZE = 256

# 失败状态
FAILURE_STATUSES = {"failed", "stopped"}


class AceError(GenerationError):
    """ACE Music 调用失败"""


def _probe(base: str) -> bool:
    """确认传入的地址是否为 ACE Music 服务"""
    request = urllib.request.Request(
        f"{base}/api/identity",
        headers={"Accept": "application/json", "User-Agent": f"refm/{__version__}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=PROBE_TIMEOUT_SEC) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, UnicodeDecodeError, ValueError):
        return False
    return isinstance(payload, dict) and payload.get("service") == "acemusic"


def _scan_url() -> str | None:
    """探测当前正在运行的 ACE Music 服务端口"""
    override = os.environ.get(URL_ENV, "").strip()
    if override:
        base = override.rstrip("/")
        return base if _probe(base) else None

    with ThreadPoolExecutor(max_workers=len(PORT_RANGE)) as pool:
        bases = [f"http://127.0.0.1:{port}" for port in PORT_RANGE]
        results = list(pool.map(_probe, bases))
    for base, ok in zip(bases, results):
        if ok:
            return base
    return None


def resolve_base_url() -> str:
    """定位 ACE Music 本地服务地址"""
    base = _scan_url()
    if base is not None:
        return base

    override = os.environ.get(URL_ENV, "").strip()
    if override:
        raise AceError(
            f"无法连接 ACE Music 服务: {override.rstrip('/')}; "
            "请先运行 acemusic service start"
        )
    raise AceError(
        "未检测到 ACE Music 本地服务; 请先运行 acemusic service start 或打开桌面应用"
    )


def find_cli() -> str | None:
    """查找 acemusic 可执行文件"""
    override = os.environ.get(CLI_ENV, "").strip()
    if override:
        path = Path(override).expanduser()
        return str(path) if path.is_file() else None

    found = shutil.which("acemusic")
    if found:
        return found

    names = (CLI_NAME, "acemusic")
    folders = [Path.home() / ".local" / "bin"]
    install_dir = os.environ.get(INSTALL_DIR_ENV, "").strip()
    if install_dir:
        folders.insert(0, Path(install_dir).expanduser())
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA", "").strip()
        if local:
            base = Path(local)
            folders.extend(
                [base / "ACE Music", base / "Programs" / "ACE Music"]
            )
        program_files = os.environ.get("ProgramFiles", "").strip()
        if program_files:
            folders.append(Path(program_files) / "ACE Music")
    for folder in folders:
        for name in names:
            candidate = folder / name
            if candidate.is_file():
                return str(candidate)
    return None


def _run_cli(
    cli: str,
    args: list[str],
    timeout: float,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """运行 acemusic 并捕获输出"""
    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(
        [cli, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=max(timeout, 1.0),
        env=env,
        creationflags=creationflags,
    )


def _cli_detail(result: subprocess.CompletedProcess[str]) -> str:
    """解析运行 acemusic失败时的输出"""
    detail = (result.stderr or "").strip() or (result.stdout or "").strip()
    if len(detail) > MAX_DETAIL:
        detail = detail[-MAX_DETAIL:]
    return detail


def _parse_json_object(raw: str) -> dict:
    """从命令输出中解析 JSON 对象"""
    text = raw.strip()
    if not text:
        return {}
    try:
        payload = json.loads(text)
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        return payload
    for line in reversed(text.splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            payload = json.loads(line)
        except ValueError:
            continue
        if isinstance(payload, dict):
            return payload
    return {}


def _stop_service(cli: str, base: str) -> None:
    """停止 ACE Music 后台服务"""
    env = os.environ.copy()
    env["ACEMUSIC_HOST"] = base
    try:
        result = _run_cli(
            cli,
            ["service", "stop", "--json"],
            STOP_TIMEOUT_SEC,
            env,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise AceError(f"关闭 ACE Music 服务失败: {exc}") from exc
    if result.returncode != 0:
        detail = _cli_detail(result)
        message = "关闭 ACE Music 服务失败"
        if detail:
            message += f": {detail}"
        raise AceError(message)


def _start_service(cli: str, timeout: float) -> str:
    """启动 ACE Music 后台服务并返回服务地址"""
    try:
        result = _run_cli(cli, ["service", "start", "--json"], timeout)
    except subprocess.TimeoutExpired as exc:
        raise AceError(
            f"等待 ACE Music 服务启动超时 ({round(timeout)} 秒)"
        ) from exc
    except OSError as exc:
        raise AceError(f"启动 ACE Music 服务失败: {exc}") from exc

    if result.returncode != 0:
        detail = _cli_detail(result)
        message = "启动 ACE Music 服务失败"
        if detail:
            message += f": {detail}"
        raise AceError(message)

    payload = _parse_json_object(result.stdout)
    host = payload.get("host")
    if not isinstance(host, str) or not host.strip():
        raise AceError("启动 ACE Music 服务后未返回服务地址")
    base = host.strip().rstrip("/")
    if not _probe(base):
        try:
            _stop_service(cli, base)
        except AceError:
            pass
        raise AceError(f"ACE Music 服务启动后无法连接: {base}")
    return base


def _error_detail(raw: str) -> str:
    """从错误响应中提取可读信息"""
    if not raw:
        return ""
    try:
        payload = json.loads(raw)
    except ValueError:
        return raw
    if isinstance(payload, dict):
        message = payload.get("error")
        if isinstance(message, str) and message:
            return message
    return raw


def _call(
    base: str,
    method: str,
    path: str,
    payload: dict | None = None,
) -> dict:
    """发送请求并返回解析后的 JSON"""
    headers = {
        "Accept": "application/json",
        "User-Agent": f"refm/{__version__}",
    }
    data = None
    if method == "POST":
        data = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        f"{base}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SEC) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read().decode("utf-8", errors="replace").strip()
        except OSError:
            raw = ""
        detail = _error_detail(raw)
        if len(detail) > MAX_DETAIL:
            detail = detail[-MAX_DETAIL:]
        message = f"ACE Music 返回 HTTP {exc.code}"
        if detail:
            message += f": {detail}"
        raise AceError(message) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AceError(f"无法访问 ACE Music 服务: {exc}") from exc

    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise AceError("解析 ACE Music 响应体 JSON 失败") from exc


def _wait_ready(base: str, deadline: float, poll_interval: float) -> None:
    """等待模型就绪"""
    info = _call(base, "GET", "/api/info")
    if info.get("readiness") == "cold":
        _call(base, "POST", "/api/model/wake", {})
        info = _call(base, "GET", "/api/info")

    while info.get("readiness") != "ready":
        if info.get("readiness") == "failed":
            raise AceError("ACE Music 模型加载失败, 请检查服务状态")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AceError("等待 ACE Music 模型超时")
        time.sleep(min(poll_interval, remaining))
        info = _call(base, "GET", "/api/info")


def _session_error(base: str, session_id: str) -> str:
    """读取会话事件中的最后一条错误信息"""
    since = 0
    reason = ""
    for _ in range(100):
        page = _call(
            base,
            "GET",
            f"/api/sessions/{session_id}/events?since={since}",
        )
        events = page.get("events") or []
        if not isinstance(events, list) or not events:
            break
        for event in events:
            if not isinstance(event, dict):
                continue
            if event.get("event") == "error":
                message = event.get("message")
                if isinstance(message, str) and message:
                    reason = message
            seq = event.get("seq")
            if isinstance(seq, int) and seq > since:
                since = seq
        if len(events) < EVENTS_PAGE_SIZE:
            break
    return reason


def _duration_ms(value: object) -> int:
    """秒换算毫秒"""
    try:
        seconds = float(value)  
    except (TypeError, ValueError):
        return 0
    if seconds < 0:
        return 0
    return int(round(seconds * 1000))


def download(base: str, session_id: str, format: str, destination: Path) -> Path:
    """下载会话音频到本地"""
    quoted = urllib.parse.quote(session_id, safe="")
    url = f"{base}/api/sessions/{quoted}/{format}"
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": f"refm/{__version__}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SEC) as response:
            with destination.open("wb") as handle:
                shutil.copyfileobj(response, handle)
    except urllib.error.HTTPError as exc:
        raise AceError(f"下载生成歌曲失败, HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AceError(f"下载生成歌曲失败: {exc}") from exc
    return destination


def _current_launch_model(launch: dict) -> str:
    """读取服务当前加载的模型 ID"""
    value = launch.get("model")
    if isinstance(value, str) and value:
        return value
    return "flash"


def _select_step15(installed: dict) -> tuple[str, str, str] | None:
    """从已安装列表中选择 ACE-Step 1.5 的 LM、DiT 和 VAE 组合"""
    entries = installed.get("step15")
    if not isinstance(entries, list):
        return None
    combos: list[tuple[str, str, str]] = []
    for entry in entries:
        if (
            isinstance(entry, (list, tuple))
            and len(entry) == 3
            and all(isinstance(item, str) for item in entry)
        ):
            combos.append((entry[0], entry[1], entry[2]))
    if not combos:
        return None
    if STEP15_DEFAULT in combos:
        return STEP15_DEFAULT
    return combos[0]


def _installed_models(installed: dict) -> list[str]:
    """列出服务中已安装的模型 ID"""
    names: list[str] = []
    if installed.get("flash"):
        names.append("ace-music-v1-flash")
    if installed.get("step15"):
        names.append("ace-step-1.5")
    if installed.get("yue2"):
        names.append("yue2")
    if installed.get("step10"):
        names.append("ace-step-1.0")
    return names


def _model_available(installed: dict, launch_model: str) -> bool:
    """检查服务是否安装了目标模型"""
    if launch_model == "flash":
        return bool(installed.get("flash"))
    if launch_model == "yue2":
        return bool(installed.get("yue2"))
    if launch_model == "ace-step-1.0":
        return bool(installed.get("step10"))
    if launch_model == "ace-step-1.5":
        return _select_step15(installed) is not None
    return False


def _install_hint() -> str:
    """缺少 acemusic 可执行文件时的安装提示"""
    return "Windows 可运行 refm setup ace, 其他平台按官方文档安装"


def _install_model(model: str) -> None:
    """调用 acemusic 下载并安装指定模型"""
    if os.environ.get(URL_ENV, "").strip():
        raise AceError(
            f"ACE Music 服务由 {URL_ENV} 指定为外部服务, 无法自动安装模型 {model}; "
            "请先在对应 ACE Music 中安装"
        )

    cli = find_cli()
    if cli is None:
        raise AceError(
            f"ACE Music 未安装模型 {model}, 且未找到 acemusic 可执行文件, 无法自动安装; "
            f"{_install_hint()}; 或用 {CLI_ENV} 指定可执行文件"
        )

    # 显式指定 --model, 避免 download 默认下载上次保存的模型
    launch_model = MODEL_TO_LAUNCH[model]
    action = "download" if launch_model == "flash" else "setup"
    args = [action, "--model", launch_model, "--json", "--quiet"]

    try:
        result = _run_cli(cli, args, INSTALL_TIMEOUT_SEC)
    except subprocess.TimeoutExpired as exc:
        raise AceError(
            f"安装 ACE Music 模型 {model} 超时 ({round(INSTALL_TIMEOUT_SEC)} 秒)"
        ) from exc
    except OSError as exc:
        raise AceError(f"安装 ACE Music 模型 {model} 失败: {exc}") from exc

    if result.returncode != 0:
        detail = _cli_detail(result)
        message = f"安装 ACE Music 模型 {model} 失败"
        if detail:
            message += f": {detail}"
        raise AceError(message)


def _ensure_installed(
    base: str | None,
    model: str,
) -> tuple[dict, bool]:
    """确认目标模型已安装, 缺少时自动安装; 返回已安装列表以及本次是否执行了安装操作"""
    if base is None:
        _install_model(model)
        return {}, True

    target = MODEL_TO_LAUNCH[model]
    installed = _call(base, "GET", "/api/models/installed")
    if _model_available(installed, target):
        return installed, False

    _install_model(model)
    installed = _call(base, "GET", "/api/models/installed")
    if not _model_available(installed, target):
        available = _installed_models(installed)
        detail = ", ".join(available) if available else "无"
        raise AceError(
            f"安装 ACE Music 模型 {model} 后仍未检测到可用模型, "
            f"当前已安装: {detail}"
        )
    return installed, True


def _start_with_install(
    cli: str,
    model: str,
    timeout: float,
    start_error: AceError,
) -> str:
    """服务启动失败时检查目标模型, 缺少则安装后重试启动"""
    failed_base = _scan_url()
    try:
        _, installed_now = _ensure_installed(failed_base, model)
    except AceError as exc:
        raise AceError(
            f"{start_error}; 自动安装模型 {model} 失败: {exc}"
        ) from exc

    if failed_base is not None and not installed_now:
        raise start_error

    try:
        return _start_service(cli, timeout)
    except AceError as exc:
        raise AceError(
            f"安装模型 {model} 后仍无法启动 ACE Music 服务: {exc}"
        ) from exc


@dataclass
class _ServiceLease:
    """ACE Music 服务记录, 复用服务时记录 cli 为 None, 非 None 时表示本次启动"""

    # 服务地址
    base: str
    cli: str | None = None


@contextlib.contextmanager
def _lease_service(
    timeout: float,
    model: str | None = None,
) -> Generator[_ServiceLease]:
    """复用已有服务，无服务时自动启动, 结束后关闭本次启动的服务"""
    failed_error = AceError("ACE Music 模型加载失败, 请检查服务状态")
    base = _scan_url()
    if base is not None:
        try:
            info = _call(base, "GET", "/api/info")
        except AceError:
            info = {}
        if info.get("readiness") != "failed":
            yield _ServiceLease(base)
            return
        if os.environ.get(URL_ENV, "").strip() or model is None:
            raise failed_error
        cli = find_cli()
        if cli is None:
            raise failed_error
        base = _start_with_install(cli, model, timeout, failed_error)
    else:
        override = os.environ.get(URL_ENV, "").strip()
        if override:
            raise AceError(
                f"无法连接 ACE Music 服务: {override.rstrip('/')}; "
                "请先运行 acemusic service start"
            )
        cli = find_cli()
        if cli is None:
            raise AceError(
                "未检测到 ACE Music 本地服务, 也未找到 acemusic 可执行文件; "
                f"请先安装 ACE Music ({_install_hint()}) 或设置 {CLI_ENV}"
            )
        try:
            base = _start_service(cli, timeout)
        except AceError as exc:
            if model is None:
                raise
            base = _start_with_install(cli, model, timeout, exc)

    lease = _ServiceLease(base, cli)
    try:
        yield lease
    except BaseException:
        try:
            _stop_service(cli, lease.base)
        except AceError:
            pass
        raise
    _stop_service(cli, lease.base)


def _ensure_model(
    base: str,
    model: str,
    timeout: float,
    poll_interval: float,
) -> str:
    """确保服务使用指定模型, 需要切换时通过设置接口重启并等待模型就绪"""
    target = MODEL_TO_LAUNCH[model]
    launch = _call(base, "GET", "/api/launch")
    if _current_launch_model(launch) == target:
        return base

    # 处理边缘情况, 用户自启ace服务时带了model参数, 该情况不支持api修改模型
    if launch.get("model_source") == "cli":
        raise AceError("ACE Music 服务由命令行参数指定模型, 请重启服务后再切换")

    installed, _ = _ensure_installed(base, model)
    # 如果指定的模型为ace-setp-1.5, 还需要配置该模型
    step_combo = _select_step15(installed) if target == "ace-step-1.5" else None

    settings = _call(base, "GET", "/api/settings")
    models_dir = settings.get("models")
    audio_dir = settings.get("audio")
    if (
        not isinstance(models_dir, str)
        or not models_dir
        or not isinstance(audio_dir, str)
        or not audio_dir
    ):
        raise AceError("ACE Music 设置中缺少模型或音频目录")

    # 获取启动配置
    saved = launch.get("saved")
    saved_launch = saved.get("launch") if isinstance(saved, dict) else None
    next_launch = dict(saved_launch) if isinstance(saved_launch, dict) else {}
    # 切换模型时丢弃旧模型的适配器和组合参数, 防止影响新模型
    for key in (
        "lora",
        "lora_scale",
        "step_lm",
        "step_dit",
        "step_vae",
        "audiocpp",
        "audiocpp_version",
    ):
        # 副本中删除旧模型参数
        next_launch.pop(key, None)
    next_launch["model"] = target
    if step_combo is not None:
        next_launch["step_lm"] = step_combo[0]
        next_launch["step_dit"] = step_combo[1]
        next_launch["step_vae"] = step_combo[2]

    _call(
        base,
        "POST",
        "/api/settings",
        {"models": models_dir, "audio": audio_dir, "launch": next_launch},
    )

    deadline = time.monotonic() + max(timeout, 0.0)
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AceError(f"等待 ACE Music 切换模型 {model} 超时")
        time.sleep(min(poll_interval, remaining))
        try:
            new_base = resolve_base_url()
            info = _call(new_base, "GET", "/api/info")
        except AceError:
            continue
        if info.get("readiness") == "failed":
            raise AceError("ACE Music 模型加载失败, 请检查服务状态")
        if info.get("readiness") != "ready":
            continue
        try:
            new_launch = _call(new_base, "GET", "/api/launch")
        except AceError:
            continue
        if _current_launch_model(new_launch) == target:
            return new_base


def _wait_sessions(
    base: str,
    session_ids: list[str],
    deadline: float,
    timeout: float,
    poll_interval: float,
) -> dict[str, dict]:
    """轮询会话直到全部完成或任一失败"""
    states: dict[str, dict] = {}
    # 未完成的会话
    pending = list(session_ids)
    while pending:
        for session_id in list(pending):
            state = _call(
                base,
                "GET",
                f"/api/sessions/{urllib.parse.quote(session_id, safe='')}",
            )
            states[session_id] = state
            status = str(state.get("status") or "")
            if status == "complete":
                pending.remove(session_id)
            elif status in FAILURE_STATUSES:
                reason = _session_error(base, session_id)
                message = f"ACE Music 会话 {session_id} 未成功, 状态: {status}"
                if reason:
                    message += f", 原因: {reason}"
                raise AceError(message)
        if not pending:
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AceError(
                f"等待 ACE Music 生成超时 ({round(timeout)} 秒), "
                f"会话: {', '.join(pending)}"
            )
        time.sleep(min(poll_interval, remaining))
    return states


def _collect_sessions(
    base: str,
    task_id: str,
    session_ids: list[str],
    states: dict[str, dict],
    output_dir: Path,
    format: str,
    model: str,
) -> EngineOutput:
    """下载已完成会话的音频并整理结果"""
    target_dir = Path(output_dir).expanduser().resolve() / task_id
    service_model = MODEL_TO_LAUNCH.get(model, model)
    songs: list[GeneratedSong] = []
    for position, session_id in enumerate(session_ids):
        target = target_dir / f"song_{position + 1}.{format}"
        temp = target.with_suffix(target.suffix + ".part")
        try:
            download(base, session_id, format, temp)
            os.replace(temp, target)
        except AceError:
            temp.unlink(missing_ok=True)
            raise
        except OSError as exc:
            temp.unlink(missing_ok=True)
            raise AceError(f"保存生成歌曲失败: {exc}") from exc
        options = states.get(session_id, {}).get("options")
        if not isinstance(options, dict):
            options = {}
        songs.append(
            GeneratedSong(
                index=position,
                id=session_id,
                duration_ms=_duration_ms(options.get("duration")),
                url=(
                    f"{base}/api/sessions/"
                    f"{urllib.parse.quote(session_id, safe='')}/{format}"
                ),
                path=str(target),
            )
        )

    resolved_seed: object = None
    first_options = states.get(session_ids[0], {}).get("options")
    if isinstance(first_options, dict):
        resolved_seed = first_options.get("seed")

    return EngineOutput(
        model=model,
        task_id=task_id,
        directory=target_dir,
        songs=songs,
        metadata={
            "service_url": base,
            "service_model": service_model,
            "session_ids": session_ids,
            "resolved_seed": resolved_seed,
        },
    )


def _known_session_ids(task_id: str, output_dir: Path) -> list[str]:
    """中断续查时从任务 ID 恢复批量会话 ID"""
    metadata_path = (
        Path(output_dir).expanduser().resolve() / task_id / "generation.json"
    )
    try:
        payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [task_id]
    values = payload.get("session_ids") if isinstance(payload, dict) else None
    if isinstance(values, list):
        cleaned = [value for value in values if isinstance(value, str) and value]
        if cleaned:
            return cleaned
    return [task_id]


class AceBackend:
    """ACE Music 本地服务引擎"""

    name = NAME
    support = EngineSupport(lyrics=True, styles=True, seed=True, model=True)

    def generate(
        self,
        request: GenerationRequest,
        output_dir: Path,
        *,
        timeout: float,
        poll_interval: float,
    ) -> EngineOutput:
        """通过本地 HTTP API 生成歌曲"""
        model = request.model or MODEL
        if model not in MODELS:
            raise AceError(f"未知模型: {model}")

        prompt = request.prompt.strip()
        if not prompt:
            raise AceError("提示词不能为空")

        if request.duration is not None:
            low, high = DURATION_RANGES[model]
            if not low <= request.duration <= high:
                raise AceError(f"{model} 的 duration 必须在 {low} 到 {high} 秒之间")

        with _lease_service(timeout, model) as lease:
            # 确保模型已就绪
            base = _ensure_model(lease.base, model, timeout, poll_interval)
            # 期间可能切换模型, 更新地址
            lease.base = base
            deadline = time.monotonic() + max(timeout, 0.0)
            _wait_ready(base, deadline, poll_interval)

            caption = prompt
            if request.styles:
                caption = ", ".join(request.styles) + ", " + caption

            payload: dict = {"caption": caption}
            if request.lyrics:
                payload["lyrics"] = request.lyrics
            if request.duration is not None:
                payload["duration"] = request.duration
            if request.seed is not None:
                payload["seed"] = request.seed
            if request.n > 1:
                payload["batch"] = request.n

            created = _call(base, "POST", "/api/sessions", payload)

            session_ids: list[str] = []
            raw_batch = created.get("batch")
            if isinstance(raw_batch, list):
                for item in raw_batch:
                    value = str(item or "")
                    if value and value not in session_ids:
                        session_ids.append(value)
            if not session_ids:
                fallback = str(created.get("id") or "")
                if fallback:
                    session_ids.append(fallback)
            if not session_ids:
                raise AceError("ACE Music 未返回会话 ID")

            states = _wait_sessions(
                base, session_ids, deadline, timeout, poll_interval
            )
            task_id = str(created.get("id") or session_ids[0])
            return _collect_sessions(
                base,
                task_id,
                session_ids,
                states,
                output_dir,
                request.format,
                model,
            )

    def resume(
        self,
        task_id: str,
        output_dir: Path,
        *,
        format: str,
        timeout: float,
        poll_interval: float,
    ) -> EngineOutput:
        """查询已有会话并下载结果"""
        with _lease_service(timeout) as lease:
            base = lease.base
            deadline = time.monotonic() + max(timeout, 0.0)
            _wait_ready(base, deadline, poll_interval)

            session_ids = _known_session_ids(task_id, output_dir)
            states = _wait_sessions(
                base, session_ids, deadline, timeout, poll_interval
            )

            launch = _call(base, "GET", "/api/launch")
            service_model = _current_launch_model(launch)
            model = LAUNCH_TO_MODEL.get(service_model, service_model)
            return _collect_sessions(
                base,
                task_id,
                session_ids,
                states,
                output_dir,
                format,
                model,
            )

    def list_models(self) -> dict[str, object]:
        """查询服务当前状态与已安装模型"""
        with _lease_service(START_TIMEOUT_SEC) as lease:
            base = lease.base
            installed = _call(base, "GET", "/api/models/installed")
            launch = _call(base, "GET", "/api/launch")
            current_launch = _current_launch_model(launch)

            models: list[dict[str, object]] = []
            for model in MODELS:
                launch_model = MODEL_TO_LAUNCH[model]
                low, high = DURATION_RANGES[model]
                models.append(
                    {
                        "model": model,
                        "installed": _model_available(installed, launch_model),
                        "current": launch_model == current_launch,
                        "duration_min": low,
                        "duration_max": high,
                    }
                )
            return {
                "engine": NAME,
                "current": LAUNCH_TO_MODEL.get(current_launch, current_launch),
                "service_url": base,
                "models": models,
            }