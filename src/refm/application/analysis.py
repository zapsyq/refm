"""分析结果落盘"""

from __future__ import annotations

import json
from pathlib import Path

from refm.domain.song import SongRecord


def save_analysis(
    kind: str,
    fields: dict,
    record: SongRecord,
    workspace: Path,
) -> Path:
    """把分析结果写入 <workspace>/analysis/<song_id>-<kind>.json"""
    analysis_dir = workspace / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    output_path = analysis_dir / f"{record.song_id}-{kind}.json"
    payload = {
        "song_id": record.song_id,
        "path": record.path,
        "sha256": record.sha256,
        **fields,
    }
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output_path