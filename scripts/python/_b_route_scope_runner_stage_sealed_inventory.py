"""Scope runner stage sealed inventory."""

from __future__ import annotations

from typing import Any


def _collect_sealed_log_authorities(_owner, b_route_dir):
    sealed_log_refs: dict[str, str] = {}

    def _collect(node: Any) -> None:
        if isinstance(node, dict):
            files = node.get("files")
            if isinstance(files, list):
                for entry in files:
                    if isinstance(entry, dict):
                        p = entry.get("path")
                        dg = entry.get("raw_digest")
                        if isinstance(p, str) and p.startswith("logs/") and isinstance(dg, str) and dg.startswith("sha256:"):
                            sealed_log_refs.setdefault(p, dg)
            for val in node.values():
                _collect(val)
        elif isinstance(node, list):
            for item in node:
                _collect(item)

    for sub in ("plans", "bindings"):
        sub_dir = b_route_dir / sub
        if sub_dir.is_dir():
            for jf in sorted(sub_dir.rglob("*.json")):
                if jf.is_file():
                    try:
                        _collect(_owner.codec.strict_json_loads(jf.read_bytes()))
                    except (OSError, _owner.codec.CodecError):
                        pass
    for top_name in ("task-origins.v1.json", "policy.v1.json"):
        top_f = b_route_dir / top_name
        if top_f.is_file():
            try:
                _collect(_owner.codec.strict_json_loads(top_f.read_bytes()))
            except (OSError, _owner.codec.CodecError):
                pass
    return sealed_log_refs
