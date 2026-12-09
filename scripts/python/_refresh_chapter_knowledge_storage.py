"""Write stable artifacts and retain rollback snapshots."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def write_json(m, path: Path, payload: Any) -> None:
    """Atomically replace JSON so a failed refresh cannot corrupt prior stable state."""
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


def sha256_bytes(m, data: bytes) -> str:
    return m.hashlib.sha256(data).hexdigest()


def canonical_artifact_bytes(m, data: bytes) -> bytes:
    """Match Git text-blob bytes so CRLF checkouts cannot poison manifest hashes."""
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _snapshot_file(m, path: Path) -> bytes | None:
    return path.read_bytes() if path.is_file() else None


def _restore_file(m, path: Path, snapshot: bytes | None) -> None:
    if snapshot is None:
        if path.exists():
            path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".restore.tmp")
    try:
        tmp.write_bytes(snapshot)
        tmp.replace(path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _canonical_payload_sha(m, payload: Any) -> str:
    raw = m.json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return m.hashlib.sha256(raw.encode("utf-8")).hexdigest()
