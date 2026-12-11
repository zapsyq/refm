"""基于 pymss 的分轨"""

from __future__ import annotations

import os
from pathlib import Path

from refm.engines.base import SeparationError, normalize_stems

# 模型缓存目录的环境变量; 未设置时使用 pymss 自己的默认位置
MODEL_DIR_ENV = "REFM_MODEL_DIR"


class PymssError(SeparationError):
    """pymss 分轨失败"""


def _ensure_available():
    """确认 pymss 可用"""
    try:
        from pymss import MSSeparator, load_audio
    except ImportError as exc:
        raise PymssError(
            "缺少 pymss 库\n"
            "  uv sync --extra pymss"
        ) from exc
    return MSSeparator, load_audio


def _model_dir() -> str | None:
    """模型缓存目录, 由环境变量指定"""
    value = os.environ.get(MODEL_DIR_ENV, "").strip()
    return value or None


def separate(
    path: str | Path,
    output_dir: str | Path,
    model: str,
) -> dict[str, Path]:
    """采用 pymss 分轨, 并返回各轨路径"""
    MSSeparator, load_audio = _ensure_available()

    model_name = (model or "").strip()
    if not model_name:
        raise PymssError("pymss 引擎需要指定模型名")

    input_path = Path(path).expanduser()
    if not input_path.is_file():
        raise PymssError(f"文件不存在: {input_path}")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        separator = MSSeparator.from_model_name(
            model_name,
            model_dir=_model_dir(),
            download=True,
            device="auto",
            output_format="wav",
        )
    except Exception as exc:
        raise PymssError(f"加载 pymss 模型失败 ({model_name}): {exc}") from exc

    try:
        sample_rate = _sample_rate(separator)
        # load_audio 返回 (音频, 采样率)
        mix, _ = load_audio(str(input_path), sr=sample_rate, downmix_stereo=True)
        results = separator.separate(mix, pbar=False)
        separated = normalize_stems(results, model_name)

        for name, audio in separated.items():
            separator.save_audio(audio, sample_rate, name, str(output_dir))
    except SeparationError:
        raise
    except Exception as exc:
        raise PymssError(f"pymss 分轨失败 ({model_name}): {exc}") from exc
    finally:
        try:
            separator.close()
        except Exception:
            # 释放失败不影响已经写出的分轨
            pass

    files = {name: output_dir / f"{name}.wav" for name in separated}
    missing = [str(path) for path in files.values() if not path.is_file()]
    if missing:
        raise PymssError("pymss 未输出完整分轨: " + ", ".join(missing))
    return files


def _sample_rate(separator) -> int:
    """读取模型配置里的采样率"""
    try:
        return int(separator.config.audio["sample_rate"])
    except Exception:
        return 44100
