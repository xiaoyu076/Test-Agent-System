from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


def load_json_config(path: str | Path | None, default: Dict[str, Any]) -> Dict[str, Any]:
    """读取 JSON 配置；没有传路径时返回默认配置。"""
    if not path:
        return default

    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    return json.loads(config_path.read_text(encoding="utf-8-sig"))


