"""Clean clone links."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _collect_plan_block_ids(_owner, node: Any, out: set[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "source_block_ids" and isinstance(v, list):
                out.update(s for s in v if type(s) is str)
            else:
                _owner._collect_plan_block_ids(v, out)
    elif isinstance(node, list):
        for item in node:
            _owner._collect_plan_block_ids(item, out)


def _refresh_log_owned_refs(_owner, node: Any, dst_root: Path) -> None:
    if isinstance(node, dict):
        if set(node) == {"owner", "ref", "files"} and isinstance(node["files"], list):
            for fitem in node["files"]:
                if isinstance(fitem, dict) and type(fitem.get("path")) is str:
                    norm = fitem["path"].replace("\\", "/").strip("/")
                    if norm.startswith("logs/") and (dst_root / norm).is_file():
                        fitem["raw_digest"] = _owner.codec.raw_digest((dst_root / norm).read_bytes())
        else:
            for v in node.values():
                _owner._refresh_log_owned_refs(v, dst_root)
    elif isinstance(node, list):
        for item in node:
            _owner._refresh_log_owned_refs(item, dst_root)
