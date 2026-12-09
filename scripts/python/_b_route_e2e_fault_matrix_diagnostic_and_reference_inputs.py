"""Diagnostic and reference inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _diag(_owner, code: codec.ReasonCode, stage: codec.Stage, entity_id: Any, expected: Any, actual: Any, resume_ref: str | None) -> dict[str, Any]:
    return _owner.codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _is_valid_six_field_diag(_owner, value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    if set(value.keys()) != set(_owner.DIAGNOSTIC_KEYS):
        return False
    return value.get("reason_code") in {c.value for c in _owner.codec.ReasonCode}


def _is_valid_obs_diag(_owner, value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    if set(value.keys()) != (set(_owner.DIAGNOSTIC_KEYS) | {"diagnostic_category", "original_locator"}):
        return False
    return _owner._is_valid_six_field_diag({k: value[k] for k in _owner.DIAGNOSTIC_KEYS})


def _encoded_json(_owner, value: Any) -> bytes:
    return (_owner.json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _put_bytes(_owner, root: Path, rel: str, data: bytes | str) -> bytes:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    dest = root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    return raw


def _put_json(_owner, root: Path, rel: str, value: Any) -> bytes:
    return _owner._put_bytes(root, rel, _owner._encoded_json(value))


def _read_json(_owner, root: Path, rel: str) -> Any:
    return _owner.codec.strict_json_loads((root / rel).read_bytes())


def _typed_ref(_owner, path: str, schema_version: str, entity_id: str, revision: int, raw: bytes) -> dict[str, Any]:
    return {
        "path": path,
        "schema_version": schema_version,
        "entity_id": entity_id,
        "revision": revision,
        "digest": _owner.codec.raw_digest(raw),
        "verification_mode": "raw",
        "codec_version": None,
    }


def _canonical_ref(_owner, root: Path, schema_version: str, rel: str, entity_id: str, revision: int) -> dict[str, Any]:
    doc = _owner._read_json(root, rel)
    return {
        "path": rel,
        "schema_version": schema_version,
        "entity_id": entity_id,
        "revision": revision,
        "digest": _owner.codec.canonical_digest(doc),
        "verification_mode": "canonical",
        "codec_version": _owner.codec.CODEC_VERSION,
    }


def _owned_ref(_owner, owner: str, ref: str, files: list[tuple[str, bytes]]) -> dict[str, Any]:
    return {
        "owner": owner,
        "ref": ref,
        "files": [{"path": p, "raw_digest": _owner.codec.raw_digest(raw)} for p, raw in files],
    }


def _four_parts(_owner, *, domain: bool, adapter: bool, binding: bool, scene: bool) -> list[dict[str, Any]]:
    specs = (
        ("domain_rules", domain, "Core deterministic domain rules."),
        ("csharp_adapter", adapter, "Thin C# adapter forwarding commands."),
        ("binding", binding, "Resource and event binding contracts."),
        ("scene", scene, "Godot scene wiring for display."),
    )
    return [
        {
            "kind": kind,
            "applicability": "applicable" if applicable else "not_applicable",
            "rationale": desc if applicable else f"{kind} is not applicable for this flow.",
            "responsibilities": [desc] if applicable else [],
        }
        for kind, applicable, desc in specs
    ]


def _stage5_resp(_owner, summary: str, stage5_meta: dict[str, Any], stage4_meta: dict[str, Any]) -> str:
    return (
        f"{summary}\n"
        f"[stage4-meta]{_owner.json.dumps(stage4_meta, ensure_ascii=False, separators=(',', ':'))}[/stage4-meta]\n"
        f"[stage5-meta]{_owner.json.dumps(stage5_meta, ensure_ascii=False, separators=(',', ':'))}[/stage5-meta]"
    )
