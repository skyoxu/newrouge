"""Replace the validated task output files atomically."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _atomic_write_many(m, updates: list[tuple[Path, Any]]) -> None:
    staged: list[tuple[Path, Path]] = []
    originals: dict[Path, bytes | None] = {}
    replaced: list[Path] = []
    try:
        for path, payload in updates:
            path.parent.mkdir(parents=True, exist_ok=True)
            originals[path] = path.read_bytes() if path.exists() else None
            fd, tmp = m.tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
            m.os.close(fd)
            temp_path = Path(tmp)
            staged.append((path, temp_path))
            temp_path.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        for path, temp_path in staged:
            m.os.replace(temp_path, path)
            replaced.append(path)
    except Exception:
        for path in reversed(replaced):
            original = originals[path]
            if original is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(original)
        raise
    finally:
        for _, temp_path in staged:
            temp_path.unlink(missing_ok=True)
