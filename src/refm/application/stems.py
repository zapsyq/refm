"""分轨分析"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from refm.application.errors import AnalysisError
from refm.domain.stems import StemResult
from refm.engines.base import SeparationError
from refm.engines.demucs import MODEL as DEMUCS_MODEL
from refm.engines.demucs import separate as separate_demucs
from refm.engines.pymss import separate as separate_pymss

# pymss 清单里 demucs 默认模型的名称
# 命中直接运行本地 demucs, 避免 pymss 重复下载相同权重
DEMUCS_EQUIVALENTS = {"htdemucs", "htdemucs4"}

# 复用本地权重时给用户看的说明, CLI 和 MCP 共用
REUSED_WEIGHT_NOTE = "pymss 指定的模型与 demucs 默认模型相同, 加载本地 demucs 权重"


def _is_demucs_model(model: str | None) -> bool:
    """权重是否与默认 demucs 权重相同"""
    return bool(model) and model.strip().lower() in DEMUCS_EQUIVALENTS


def separate_stems(
    path: str | Path,
    workspace: Path,
    *,
    engine: str = "demucs",
    model: str | None = None,
) -> StemResult:
    """分轨并写入工作区

    模型必须输出四条核心分轨; 多余轨道一并保存, 但不参与后续分析。
    """
    if engine not in {"demucs", "pymss"}:
        raise AnalysisError(f"未知引擎: {engine}")
    if engine == "demucs" and model:
        raise AnalysisError("--model 仅用于 pymss 引擎")
    if engine == "pymss" and not model:
        raise AnalysisError("pymss 需要指定 --model")
    if engine == "pymss" and _is_demucs_model(model):
        # 模型与 demucs 默认相同, 直接使用 demucs 引擎
        engine = "demucs"
        model = None

    output_dir = workspace / "stems"
    output_dir.mkdir(parents=True, exist_ok=True)

    # 临时目录放在输出目录下, 保证移动到最终位置是同盘原子操作
    # 分轨是目录树, 用TemporaryDirectory包成一个临时目录
    with tempfile.TemporaryDirectory(dir=output_dir) as temp_dir:
        try:
            if engine == "pymss":
                assert model is not None
                stems = separate_pymss(path, temp_dir, model)
                model_name = model
            else:
                stems = separate_demucs(path, temp_dir)
                model_name = DEMUCS_MODEL
        except SeparationError as exc:
            raise AnalysisError(str(exc)) from exc

        final: dict[str, str] = {}
        try:
            for name, source in stems.items():
                target = output_dir / f"{name}.wav"
                os.replace(source, target)
                final[name] = str(target)
        except OSError as exc:
            raise AnalysisError(f"写入分轨失败: {exc}") from exc

        # 更换模型后可能遗留多余分轨, 删除
        _remove_stale(output_dir, final)

    return StemResult(model=model_name, stems=final, engine=engine)


def _remove_stale(folder: Path, keep: dict[str, str]) -> None:
    """删除本次未生成, 但目录中存在的分轨文件"""
    keep_names = {Path(path).name for path in keep.values()}
    for path in folder.glob("*.wav"):
        if path.name in keep_names:
            continue
        try:
            path.unlink()
        except OSError:
            # 删不掉就留着, 不影响本次结果
            pass
