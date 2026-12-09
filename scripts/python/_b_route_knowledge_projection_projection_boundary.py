"""Knowledge projection projection boundary."""

from __future__ import annotations

from typing import Any


def _knowledge_boundary(_owner, ctx: _Context) -> dict[str, Any]:
    reader = ctx.reader if ctx.mode == "main" else _owner._WorkspaceReader(ctx.root, record=False)
    raw = reader.read(_owner.SOURCE_EXCLUSIONS_PATH)
    prefixes = {rule["path_prefix"] for rule in _owner._exclusion_rules(raw) if type(rule.get("path_prefix")) is str}
    checked = {prefix: prefix in prefixes for prefix in ("logs", "backup", "docs/migration")}
    return {
        "source_exclusions_path": _owner.SOURCE_EXCLUSIONS_PATH,
        "source_exclusions_source": "refs/heads/main" if isinstance(reader, _owner._GitReader) else "local-workspace",
        "source_exclusions_sha256": _owner._sha256(raw) if raw is not None else None,
        "excluded_prefixes_checked": checked,
        "logs_excluded_from_global_search": all(checked.values()),
        "logs_role": "explicit_backlink_only",
        "registered_closure_sources": ["chapter3", "chapter5"],
        "workspace_views": list(_owner.WORKSPACE_TOPOLOGY_VIEWS),
        "canonical_requires_trusted_ref": True,
        "implicit_global_refresh_performed": False,
        "control_plane_modified": False,
    }


def _snapshot_digest(_owner, mode: str, provenance: dict[str, Any], reader: Any) -> str:
    inputs = sorted([path, digest] for path, digest in reader.digests.items()
                    if not path.startswith("logs/"))
    return _owner.codec.canonical_digest({"mode": mode, "authority_ref": provenance["authority_ref"],
                                   "snapshot_commit": provenance.get("snapshot_commit"), "inputs": inputs})


def _local_clear_boundary(
    _owner, ctx: _Context, chain: dict[str, Any], manifests: list[dict[str, Any]],
    clears: list[dict[str, Any]], recovery: dict[str, Any],
) -> dict[str, Any]:
    return {
        "formal_git_adoptions": {"path": _owner.CATALOG_PATH, "status": chain["status"] if chain["present"] else "absent",
                                 "records_valid": sum(1 for r in ctx.records.values() if r["status"] == "valid"),
                                 "validated_by": "own catalog/receipt/source chain"},
        "cumulative_mvg_baselines": [{"path": m["path"], "sha256": m["sha256"], "status": m["status"]}
                                     for m in manifests],
        "clear_audit_trail": clears,
        "current_local_epoch": recovery.get("current_epoch"),
        "formal_adoptions_independent_of_local_epoch": True,
        "local_clear_removes_formal_records": False,
    }
