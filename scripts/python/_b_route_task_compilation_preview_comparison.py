"""Task compilation preview comparison."""

from __future__ import annotations

from typing import Any


def _preview_digest_of(_owner, preview_doc: dict[str, Any]) -> str:
    keys = (
        "schema_version",
        "ok",
        "stable",
        "plan_id",
        "scope_id",
        "audit_ref",
        "authorization",
        "old_done_satisfies_new_obligations",
        "permanent_task_ids_allocated",
        "source_audit",
        "protection",
        "manifest_baseline",
        "requirement_accounting",
        "reuse_inventory",
        "view_deltas",
        "binding_preview",
        "origins_preview",
        "schema_compatibility",
        "diagnostics",
        "observations",
    )
    payload = {key: preview_doc[key] for key in keys}
    return _owner.codec.canonical_digest(payload)


def _strip_preview_status(_owner, deltas: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    cleaned: dict[str, list[dict[str, Any]]] = {"back": [], "gameplay": []}
    for view in ("back", "gameplay"):
        for row in deltas.get(view, []):
            item = _owner.deepcopy(row)
            item.pop("status", None)
            if isinstance(item.get("lineage"), dict):
                item["lineage"].pop("source_status", None)
                item["lineage"].pop("source_statuses", None)
            cleaned[view].append(item)
    return cleaned


def _verify_preview_equivalence(_owner, supplied: dict[str, Any], live: dict[str, Any], *, preview_path: str) -> None:
    _owner._require(
        live.get("ok") is True and live.get("stable") is True,
        "live ok/stable 3.1 preview revalidation",
        live.get("diagnostics"),
        _owner.codec.ReasonCode.INPUT_STALE,
        resume_ref=preview_path,
    )
    if live.get("preview_digest") == supplied.get("preview_digest"):
        return
    # Allow ONLY lawful Task status advancement when every non-triplet observation
    # and the status-free preview semantics/bindings/origins remain identical.
    triplet_set = {p.casefold() for p in _owner.TRIPLET.values()}
    supplied_obs = {
        row["path"]: row for row in supplied.get("observations", [])
        if row["path"].casefold() not in triplet_set
    }
    live_obs = {
        row["path"]: row for row in live.get("observations", [])
        if row["path"].casefold() not in triplet_set
    }
    _owner._require(
        supplied_obs == live_obs,
        "unchanged non-triplet observations since 3.1 preview",
        preview_path,
        _owner.codec.ReasonCode.INPUT_STALE,
        resume_ref=preview_path,
    )
    for key in (
        "plan_id",
        "scope_id",
        "audit_ref",
        "source_audit",
        "protection",
        "manifest_baseline",
        "requirement_accounting",
        "binding_preview",
        "origins_preview",
        "schema_compatibility",
    ):
        _owner._require(
            _owner.codec.canonical_digest(supplied.get(key)) == _owner.codec.canonical_digest(live.get(key)),
            f"unchanged 3.1 preview {key}",
            key,
            _owner.codec.ReasonCode.INPUT_STALE,
            resume_ref=preview_path,
        )
    _owner._require(
        _owner.codec.canonical_digest(_owner._strip_preview_status(supplied["view_deltas"]))
        == _owner.codec.canonical_digest(_owner._strip_preview_status(live["view_deltas"])),
        "unchanged status-free 3.1 view_deltas",
        preview_path,
        _owner.codec.ReasonCode.INPUT_STALE,
        resume_ref=preview_path,
    )
