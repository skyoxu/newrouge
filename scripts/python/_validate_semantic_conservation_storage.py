"""Read, write and hash semantic conservation artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def load_json(m, path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    return m.codec.strict_json_loads(path.read_text(encoding="utf-8"))


def write_json(m, path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def sha256_file(m, path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    return m.hashlib.sha256(text.encode("utf-8")).hexdigest()
