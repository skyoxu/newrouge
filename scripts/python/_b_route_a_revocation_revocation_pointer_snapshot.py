"""Revocation pointer snapshot."""

from __future__ import annotations

from pathlib import Path


def _pointer_snapshot(_owner, root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in _owner.PROTECTED_KNOWLEDGE_POINTERS:
        raw = _owner._read_bytes(root, rel, optional=True)
        snap[rel] = _owner.codec.raw_digest(raw) if raw is not None else None
    return snap


def _protected_state_snapshot(_owner, root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in (
        _owner.POLICY_PATH,
        _owner.ORIGINS_PATH,
        _owner.CATALOG_PATH,
        *_owner.a_exit_gate.TRIPLET.values(),
        *_owner.PROTECTED_KNOWLEDGE_POINTERS,
    ):
        raw = _owner._read_bytes(root, rel, optional=True)
        snap[rel] = _owner.codec.raw_digest(raw) if raw is not None else None
    return snap
