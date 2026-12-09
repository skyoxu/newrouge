"""Task preview preview manifest."""

from __future__ import annotations

from typing import Any


def _load_optional_manifest(
    _owner, obs: preflight.Observations, manifest_ref: str | None,
) -> dict[str, Any] | None:
    if not manifest_ref:
        return None
    m_path = _owner.preflight.path(manifest_ref)
    raw = obs.read(m_path)
    doc = _owner.codec.strict_json_loads(raw)
    if type(doc) is not dict:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            owning_stage="3C",
            entity_id=m_path,
            expected="MVG manifest JSON object",
            actual=type(doc).__name__,
            resume_ref=m_path,
            path=m_path,
        )
    return {
        "path": m_path,
        "raw_digest": _owner.codec.raw_digest(raw),
        "canonical_digest": _owner.codec.canonical_digest(doc),
        "document": doc,
        "owned_ref": {
            "owner": "manifest",
            "ref": m_path,
            "files": [{"path": m_path, "raw_digest": _owner.codec.raw_digest(raw)}],
        },
    }
