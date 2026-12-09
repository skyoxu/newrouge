"""Chapter6 gate disk writes."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _atomic_write_json(_owner, path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{_owner.uuid.uuid4().hex[:8]}.tmp")
    raw = (_owner.json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    try:
        tmp.write_bytes(raw)
        _owner.os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
