"""Chapter6 recovery local observations."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _safe_read_jsonl(_owner, path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if not text:
                continue
            try:
                item = _owner.codec.strict_json_loads(text)
            except Exception:
                continue
            if isinstance(item, dict):
                rows.append(item)
    except OSError:
        return []
    return rows


def _repo_rel(_owner, root: Path, path: Path | None) -> str:
    if path is None:
        return ""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve()).replace("\\", "/")


def _extract_resume_ref(_owner, diags: list[dict[str, Any]]) -> str | None:
    for item in diags:
        if isinstance(item, dict):
            ref = item.get("resume_ref")
            if isinstance(ref, str) and ref.strip():
                return ref.strip()
    return None


def _file_raw_digest(_owner, path: Path) -> str | None:
    if not path.is_file():
        return None
    try:
        return _owner.codec.raw_digest(path.read_bytes())
    except OSError:
        return None


def _normalize_digest_hex(_owner, raw: Any) -> str | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    val = raw.strip().lower()
    if val.startswith("sha256:"):
        val = val.split(":", 1)[1]
    return val if _owner.re.fullmatch(r"[0-9a-f]{64}", val) else None
