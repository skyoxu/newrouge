"""Write evidence and compute stable task and source identities."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _write_json(m, path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(
            m.json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        tmp.replace(path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _sha_bytes(m, data: bytes) -> str:
    return m.hashlib.sha256(data).hexdigest()


def _sha_file(m, path: Path) -> str:
    return m._sha_bytes(path.read_bytes())


def _sha_text(m, text: str) -> str:
    return m.hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical_sha(m, payload: Any) -> str:
    raw = m.json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return m._sha_text(raw)


def _canonical_task_id(m, value: Any) -> str:
    if value is None or isinstance(value, bool):
        return ""
    text = str(value).strip()
    if m.re.fullmatch(r"\d+\.0", text):
        return text[:-2]
    return text


def _source_slice(m, text: str, block: dict[str, Any]) -> str:
    start = block.get("source_char_start")
    end = block.get("source_char_end_exclusive")
    if isinstance(start, int) and isinstance(end, int) and 0 <= start <= end <= len(text):
        return text[start:end].rstrip()
    line_start = int(block.get("line_start") or 1)
    line_end = int(block.get("line_end") or line_start)
    lines = text.splitlines()
    if line_start < 1 or line_end < line_start or line_end > len(lines):
        raise ValueError(f"invalid source line range for {block.get('block_id')}")
    return "\n".join(lines[line_start - 1:line_end]).rstrip()
