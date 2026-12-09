"""Clone fixture primitives."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _encoded_json(_owner, value: Any) -> bytes:
    return (_owner.json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _put_file(_owner, root: Path, rel: str, data: bytes | str) -> bytes:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    dest = root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    return raw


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


def _owned_ref(_owner, owner: str, ref: str, files: list[tuple[str, bytes]]) -> dict[str, Any]:
    return {
        "owner": owner,
        "ref": ref,
        "files": [{"path": p, "raw_digest": _owner.codec.raw_digest(raw)} for p, raw in files],
    }


def _probe_four_parts(_owner) -> list[dict[str, Any]]:
    return [
        {
            "kind": kind,
            "applicability": "applicable" if applicable else "not_applicable",
            "rationale": desc,
            "responsibilities": [desc] if applicable else [],
        }
        for kind, applicable, desc in (
            ("domain_rules", True, "Deterministic core domain logic."),
            ("csharp_adapter", True, "Thin C# command adapter."),
            ("binding", True, "Contract and event bindings."),
            ("scene", False, "No scene needed for this synthetic probe."),
        )
    ]


def _probe_flow(_owner, flow_id: str, req_ids: list[str]) -> dict[str, Any]:
    return {
        "id": flow_id,
        "requirement_ids": req_ids,
        "entry": f"enter:{flow_id}",
        "entry_condition": f"ready:{flow_id}",
        "success_end": f"done:{flow_id}",
        "branches": [
            {"kind": "failure", "rationale": "Reject invalid command.", "description": "Abort cleanly."},
            {"kind": "cancel", "rationale": "Allow cancel.", "description": "Return safely."},
            {"kind": "return", "rationale": "Return to caller.", "description": "Exit flow."},
        ],
        "handoffs": [],
        "state_owners": [],
        "parts": _owner._probe_four_parts(),
        "observable_result": f"observed:{flow_id}",
        "verification_targets": [f"verify:{flow_id}"],
        "loops": [],
    }
