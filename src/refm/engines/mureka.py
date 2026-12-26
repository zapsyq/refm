"""基于 Mureka API 的歌曲生成"""

from __future__ import annotations

import json
import os
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from refm import __version__
from refm.domain.generation import (
    GeneratedSong,
    GenerationRequest,
    RemixRequest,
)
from refm.engines.generation import EngineOutput, EngineSupport, GenerationError

NAME = "mureka"
DEFAULT_BASE_URL = "https://api.mureka.cn"
BASE_URL_ENV = "MUREKA_BASE_URL"
API_KEY_ENV = "MUREKA_API_KEY"
REQUEST_TIMEOUT_SEC = 60.0
DOWNLOAD_TIMEOUT_SEC = 300.0
MAX_DETAIL = 2000

MODELS = ("auto", "mureka-7.6", "mureka-o2", "mureka-8", "mureka-9", "mureka-9.5")
REMIX_MODELS = ("mureka-8", "mureka-9.5")
STYLES = (
    "pop",
    "rock",
    "jazz",
    "r&b",
    "edm",
    "ambient",
    "folk",
    "latin",
    "k-pop",
    "j-pop",
    "house",
    "gospel",
    "lo-fi",
)
DURATION_MIN = 120
DURATION_MAX = 300
DURATION_MODEL = "mureka-9.5"

PROMPT_EASY_MAX = 2000
PROMPT_SONG_MAX = 1024
REMIX_PROMPT_MAX = 1024
LYRICS_MAX = 5000
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

TERMINAL_STATUSES = {"failed", "timeouted", "cancelled"}


class MurekaError(GenerationError):
    """Mureka API 调用失败"""


def _base_url() -> str:
    """API 地址, 可由环境变量覆盖"""
    value = os.environ.get(BASE_URL_ENV, "").strip()
    return (value or DEFAULT_BASE_URL).rstrip("/")


def _api_key() -> str:
    """读取 API Key"""
    value = os.environ.get(API_KEY_ENV, "").strip()
    if not value:
        raise MurekaError(f"缺少 {API_KEY_ENV} 环境变量")
    return value


def _error_message(raw: str) -> str:
    """从错误响应中提取可读信息"""
    if not raw:
        return ""
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = None

    if isinstance(payload, dict):
        for key in ("message", "error", "detail"):
            value = payload.get(key)
            if isinstance(value, str) and value:
                return value
            if isinstance(value, dict):
                message = value.get("message")
                if isinstance(message, str) and message:
                    return message
    return raw


def _send(request: urllib.request.Request) -> dict:
    """发送请求并解析 JSON 响应"""
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SEC) as response:
            body = response.read()
    # HTTP 错误处理
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read().decode("utf-8", errors="replace").strip()
        except OSError:
            raw = ""
        detail = _error_message(raw)
        if len(detail) > MAX_DETAIL:
            detail = detail[-MAX_DETAIL:]
        message = f"Mureka API 返回 HTTP {exc.code}"
        if detail:
            message += f": {detail}"
        raise MurekaError(message) from exc
    # 网络错误处理
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise MurekaError(f"无法访问 Mureka API: {exc}") from exc

    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise MurekaError("解析 Mureka API 响应体 JSON 失败") from exc


def _headers() -> dict[str, str]:
    """构造带认证的公共请求头"""
    return {
        "Authorization": f"Bearer {_api_key()}",
        "Accept": "application/json",
        "User-Agent": f"refm/{__version__}",
    }


def _request(method: str, path: str, payload: dict | None = None) -> dict:
    """发送 JSON 请求"""
    headers = _headers()
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        f"{_base_url()}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    return _send(request)


def upload_audio(path: str | Path, purpose: str) -> str:
    """上传音频或 MIDI 文件, 返回文件 ID"""
    file_path = Path(path).expanduser()
    if not file_path.is_file():
        raise MurekaError(f"文件不存在: {file_path}")
    if file_path.stat().st_size > MAX_UPLOAD_BYTES:
        raise MurekaError(f"上传文件大小超过限制, 最大为10 MB: {file_path}")
    try:
        content = file_path.read_bytes()
    except OSError as exc:
        raise MurekaError(f"读取上传文件失败: {exc}") from exc

    boundary = uuid.uuid4().hex
    filename = f"upload{file_path.suffix.lower()}"
    body = b"".join(
        [
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="purpose"\r\n\r\n'
                f"{purpose}\r\n"
            ).encode("utf-8"),
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                f"Content-Type: application/octet-stream\r\n\r\n"
            ).encode("utf-8"),
            content,
            f"\r\n--{boundary}--\r\n".encode("utf-8")
        ]
    )
    headers = _headers()
    headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    request = urllib.request.Request(
        f"{_base_url()}/v1/files/upload",
        data=body,
        headers=headers,
        method="POST",
    )
    payload = _send(request)
    upload_id = str(payload.get("id") or "").strip()
    if not upload_id:
        raise MurekaError("Mureka 未返回上传文件 ID")
    return upload_id


def submit_easy_generate(
    *,
    prompt: str,
    model: str,
    n: int,
    styles: list[str] | None = None,
    duration: int | None = None,
) -> dict:
    """提交提示词生成歌曲任务, 返回任务信息"""
    payload: dict = {"model": model, "n": n, "prompt": prompt}
    if styles:
        payload["styles"] = styles
    if duration is not None:
        payload["duration"] = duration
    return _request("POST", "/v1/song/easy-generate", payload)


def submit_song_generate(
    *,
    lyrics: str,
    model: str,
    n: int,
    prompt: str | None = None,
    duration: int | None = None,
    melody_id: str | None = None,
) -> dict:
    """提交歌词生成歌曲任务, 返回任务信息"""
    payload: dict = {"lyrics": lyrics, "model": model, "n": n}
    if prompt:
        payload["prompt"] = prompt
    if duration is not None:
        payload["duration"] = duration
    if melody_id:
        payload["melody_id"] = melody_id
    return _request("POST", "/v1/song/generate", payload)


def submit_remix(
    *,
    upload_audio_id: str,
    prompt: str,
    n: int,
    lyrics: str | None = None,
    model: str | None = None,
) -> dict:
    """提交 Remix 任务, 返回任务信息"""
    payload: dict = {"upload_audio_id": upload_audio_id, "prompt": prompt, "n": n}
    if lyrics:
        payload["lyrics"] = lyrics
    if model is not None:
        payload["model"] = model
    return _request("POST", "/v1/song/remix", payload)


def query_task(task_id: str) -> dict:
    """查询歌曲生成任务"""
    quoted = urllib.parse.quote(task_id, safe="")
    return _request("GET", f"/v1/song/query/{quoted}")


def download(url: str, destination: str | Path) -> Path:
    """下载歌曲文件到本地"""
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": f"refm/{__version__}"})
    try:
        with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SEC) as response:
            with target.open("wb") as handle:
                shutil.copyfileobj(response, handle)
    except urllib.error.HTTPError as exc:
        raise MurekaError(f"下载歌曲失败, HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise MurekaError(f"下载歌曲失败: {exc}") from exc
    return target


def _wait(task_id: str, task: dict, timeout: float, poll_interval: float) -> dict:
    """轮询任务直到成功或失败, 解析Meruka返回的响应体"""
    deadline = time.monotonic() + max(timeout, 0.0)
    while True:
        status = str(task.get("status") or "")
        if status == "succeeded":
            return task
        if status in TERMINAL_STATUSES:
            reason = str(task.get("failed_reason") or "").strip()
            message = f"生成任务 {task_id} 未成功, 状态: {status}"
            if reason:
                message += f", 原因: {reason}"
            raise MurekaError(message)

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise MurekaError(
                f"等待生成任务 {task_id} 超时 ({round(timeout)} 秒), 可用该任务 ID 查询"
            )
        time.sleep(min(poll_interval, remaining))
        task = query_task(task_id)


def _choice_url(choice: dict, format: str) -> str:
    """按格式取歌曲下载地址"""
    key = "url" if format == "mp3" else f"{format}_url"
    value = choice.get(key)
    return value if isinstance(value, str) and value else ""


def _to_int(value: object, fallback: int) -> int:
    """把接口返回的数值转成整数, 无效时用默认值"""
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return fallback


def _collect_output(
    task: dict,
    task_id: str,
    output_dir: Path,
    format: str,
    fallback_model: str,
) -> EngineOutput:
    """下载已完成任务的歌曲并整理结果"""
    choices = task.get("choices")
    if not isinstance(choices, list) or not choices:
        raise MurekaError(f"生成任务 {task_id} 未返回歌曲")

    target_dir = Path(output_dir).expanduser().resolve() / task_id
    songs: list[GeneratedSong] = []
    for position, choice in enumerate(choices):
        index = _to_int(choice.get("index"), position)
        source_url = _choice_url(choice, format)
        if not source_url:
            raise MurekaError(f"第 {index + 1} 首歌曲无 {format} 下载地址")

        target = target_dir / f"song_{index + 1}.{format}"
        temp = target.with_suffix(target.suffix + ".part")
        try:
            download(source_url, temp)
            os.replace(temp, target)
        except MurekaError:
            temp.unlink(missing_ok=True)
            raise
        except OSError as exc:
            temp.unlink(missing_ok=True)
            raise MurekaError(f"保存生成歌曲失败: {exc}") from exc

        songs.append(
            GeneratedSong(
                index=index,
                id=str(choice.get("id") or ""),
                duration_ms=_to_int(choice.get("duration"), 0),
                url=source_url,
                path=str(target),
            )
        )

    return EngineOutput(
        model=str(task.get("model") or fallback_model),
        task_id=task_id,
        directory=target_dir,
        songs=songs,
        metadata={
            "created_at": task.get("created_at"),
            "finished_at": task.get("finished_at"),
            "watermarked": task.get("watermarked"),
        },
    )


class MurekaBackend:
    """Mureka 云端 API 引擎"""

    name = NAME
    support = EngineSupport(
        lyrics=True, styles=True, seed=False, model=True, melody=True
    )

    def generate(
        self,
        request: GenerationRequest,
        output_dir: Path,
        *,
        timeout: float,
        poll_interval: float,
    ) -> EngineOutput:
        """通过 Mureka API 生成歌曲"""
        model = request.model or "auto"
        if model not in MODELS:
            raise MurekaError(f"未知模型: {model}")

        if request.duration is not None:
            if request.melody:
                raise MurekaError("--duration 不能与 --melody 同时使用")
            if model != DURATION_MODEL:
                raise MurekaError(f"目标时长仅支持 {DURATION_MODEL} 模型")
            if not DURATION_MIN <= request.duration <= DURATION_MAX:
                raise MurekaError(
                    f"目标时长必须在 {DURATION_MIN} 到 {DURATION_MAX} 秒之间"
                )

        if request.melody or request.lyrics:
            if request.melody and model == "mureka-o2":
                raise MurekaError("mureka-o2 不支持旋律输入")
            if request.styles:
                raise MurekaError("--styles 不支持与 --lyrics 或 --melody 同时使用")
            if not request.lyrics:
                raise MurekaError("--melody 需要同时提供 --lyrics")
            if len(request.lyrics) > LYRICS_MAX:
                raise MurekaError(f"歌词最长 {LYRICS_MAX} 个字符")
            if len(request.prompt) > PROMPT_SONG_MAX:
                raise MurekaError(f"提示词最长 {PROMPT_SONG_MAX} 个字符")
            melody_id = None
            if request.melody:
                melody_id = upload_audio(request.melody, "melody")
            task = submit_song_generate(
                lyrics=request.lyrics,
                model=model,
                n=request.n,
                prompt=request.prompt or None,
                duration=request.duration,
                melody_id=melody_id,
            )
        else:
            if not request.prompt:
                raise MurekaError("提示词不能为空")
            if len(request.prompt) > PROMPT_EASY_MAX:
                raise MurekaError(f"提示词最长 {PROMPT_EASY_MAX} 个字符")
            for style in request.styles:
                if style not in STYLES:
                    raise MurekaError(f"未知风格: {style}")
            task = submit_easy_generate(
                prompt=request.prompt,
                model=model,
                n=request.n,
                styles=list(request.styles) or None,
                duration=request.duration,
            )

        task_id = str(task.get("id") or "").strip()
        if not task_id:
            raise MurekaError("Mureka 未返回任务 ID")

        task = _wait(task_id, task, timeout, poll_interval)
        return _collect_output(task, task_id, output_dir, request.format, model)

    def resume(
        self,
        task_id: str,
        output_dir: Path,
        *,
        format: str,
        timeout: float,
        poll_interval: float,
    ) -> EngineOutput:
        """查询已有任务并下载结果"""
        task = query_task(task_id)
        task = _wait(task_id, task, timeout, poll_interval)
        return _collect_output(task, task_id, output_dir, format, "mureka")

    def remix(
        self,
        request: RemixRequest,
        output_dir: Path,
        *,
        timeout: float,
        poll_interval: float,
    ) -> EngineOutput:
        """通过 Mureka API 对音频执行 Remix"""
        if not request.prompt:
            raise MurekaError("提示词不能为空")
        if len(request.prompt) > REMIX_PROMPT_MAX:
            raise MurekaError(f"提示词最长 {REMIX_PROMPT_MAX} 个字符")
        if request.lyrics is not None and len(request.lyrics) > LYRICS_MAX:
            raise MurekaError(f"歌词最长 {LYRICS_MAX} 个字符")
        if request.model is not None and request.model not in REMIX_MODELS:
            raise MurekaError(f"未知模型: {request.model}")

        upload_id = upload_audio(request.source, "remix")
        task = submit_remix(
            upload_audio_id=upload_id,
            prompt=request.prompt,
            n=request.n,
            lyrics=request.lyrics,
            model=request.model,
        )
        task_id = str(task.get("id") or "").strip()
        if not task_id:
            raise MurekaError("Mureka 未返回任务 ID")

        task = _wait(task_id, task, timeout, poll_interval)
        return _collect_output(
            task, task_id, output_dir, request.format, request.model or "mureka"
        )

    def list_models(self) -> dict[str, object]:
        """列出 Mureka 支持的模型"""
        return {
            "engine": NAME,
            "current": None,
            "models": [
                {
                    "model": name,
                    "installed": None,
                    "current": None,
                    "duration_min": None,
                    "duration_max": None,
                }
                for name in MODELS
            ],
        }