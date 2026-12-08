"""Entrypoint parity win projection."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def verify_projection_vs_irrelevant_change(
    _owner,
    root: Path | str,
    *,
    task_id: Any,
    baseline_input_set: dict[str, Any],
) -> dict[str, Any]:
    """Compare baseline InputSet against live InputSet to separate projection drift from irrelevant changes."""
    root_path = _owner.task_resolver._validate_root(Path(root))
    tid = _owner.ch6_gate.parse_strict_task_id(task_id)
    live = _owner.input_set.resolve_input_set(root_path, tid, baseline=baseline_input_set)
    freshness = live.get("freshness") if isinstance(live.get("freshness"), dict) else {}
    invalidated_items = [it for it in (freshness.get("invalidated_items") or []) if isinstance(it, dict)]
    if freshness.get("compared"):
        same = bool(freshness.get("fresh"))
    else:
        same = bool(live.get("ok")) and (
            live.get("input_set_digest") == baseline_input_set.get("input_set_digest")
        )
    projection_categories = {"task_definition", "task_projection", "dependency_task", "flow_peer_task"}
    projection_changed = (not same) and any(
        str(it.get("category") or "") in projection_categories for it in invalidated_items
    )
    if not same and not projection_changed:
        base_proj_map = {
            (str(it.get("category") or ""), str(it.get("locator") or "")): it.get("normalized_digest")
            for it in (baseline_input_set.get("items") or [])
            if isinstance(it, dict) and str(it.get("category") or "") in projection_categories
        }
        live_proj_map = {
            (str(it.get("category") or ""), str(it.get("locator") or "")): it.get("normalized_digest")
            for it in (live.get("items") or [])
            if isinstance(it, dict) and str(it.get("category") or "") in projection_categories
        }
        if base_proj_map != live_proj_map:
            projection_changed = True
    changed_reasons = [
        f"{it.get('category')}:{it.get('locator')}:{it.get('change_kind')}"
        for it in invalidated_items
    ]
    rstage = freshness.get("return_stage") if not same else None
    if not same and rstage is None:
        rstage = "3C" if projection_changed else (live.get("return_stage") or "5")
    return {
        "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
        "ok": bool(live.get("ok")),
        "task_id": tid,
        "input_set_reusable": same,
        "projection_changed": projection_changed,
        "baseline_input_set_digest": baseline_input_set.get("input_set_digest"),
        "live_input_set_digest": live.get("input_set_digest"),
        "return_stage": rstage,
        "changed_components": changed_reasons,
        "reason_code": _owner.codec.ReasonCode.OK.value if same else _owner.codec.ReasonCode.INPUT_STALE.value,
        "diagnostics": list(live.get("diagnostics") or []),
        **_owner.INVARIANT_FLAGS,
    }
