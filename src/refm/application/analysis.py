"""保存音频分析结果基底"""

from __future__ import annotations

import json
from pathlib import Path

from refm.application.workspace import read_project


def save_analysis(
    kind: str,
    fields: dict,
    workspace: Path,
) -> Path:
    """把分析结果写入 <project>/analysis/<kind>.json"""
    project = read_project(workspace)
    analysis_dir = workspace / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    output_path = analysis_dir / f"{kind}.json"
    payload = {
        "song_id": project["song_id"],
        "path": project["path"],
        "sha256": project["sha256"],
        **fields,
    }
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output_path
