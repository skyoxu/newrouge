"""Adapter verification."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def verify_reward_thin_adapter(_owner, root: Path | str, *, plan_id: str, gdunit_report: str | None, chapter7_report: str | None) -> dict[str, Any]:
    """Execute fast read-only Story 5.5 verification covering AC-1 through AC-5."""
    root_resolved = _owner.observability._validate_root(root)
    pl_id = _owner.reward_core.validate_id_arg(plan_id, "plan_id")
    diagnostics: list[dict[str, _owner.Any]] = []

    before_knowledge = _owner.reward_core._snapshot_knowledge_pointers(root_resolved)
    baseline_doc = _owner.reward_core._safe_read_json(root_resolved, _owner.reward_core.REWARD_SCOPE_BASELINE_PATH, diagnostics)
    baseline_digests: dict[str, str] = {}
    if isinstance(baseline_doc, dict):
        rgm = baseline_doc.get("reuse_gap_map")
        if isinstance(rgm, dict) and isinstance(rgm.get("tracked_file_digests"), list):
            for entry in rgm["tracked_file_digests"]:
                if isinstance(entry, dict) and isinstance(entry.get("path"), str) and isinstance(entry.get("normalized_digest"), str):
                    baseline_digests[entry["path"]] = entry["normalized_digest"]

    ac1, ctx, sources = _owner._verify_ac1(root_resolved, pl_id, diagnostics)
    ac2, wiring = _owner._verify_ac2(root_resolved, ctx, sources, baseline_digests, diagnostics)
    ac3 = _owner._verify_ac3(root_resolved, sources, wiring, gdunit_report, chapter7_report, diagnostics)
    ac4 = _owner._verify_ac4(root_resolved, sources, diagnostics)
    ac5 = _owner._verify_ac5(root_resolved, ctx, before_knowledge, diagnostics)

    ok = len(diagnostics) == 0
    invariants_out = {"thin_adapter_verified": bool(ok), **_owner.INVARIANTS}
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "story_key": _owner.STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": _owner.dt.datetime.now(_owner.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plan_id": pl_id,
        "consumer_task_id": _owner.EXPECTED_CONSUMER_TASK_ID,
        "business_id": _owner.EXPECTED_BUSINESS_ID,
        "flow_id": _owner.EXPECTED_FLOW_ID,
        "logical_flow_key": _owner.EXPECTED_LOGICAL_FLOW_KEY,
        "ac1_task135_origin_standalone_scene_and_thin_adapter": ac1,
        "ac2_manual_zones_assets_localization_and_bounded_scope": ac2,
        "ac3_fail_closed_bindings_and_evidence_tier_separation": ac3,
        "ac4_duplicate_submit_guard_and_session_handoff_to_5_6": ac4,
        "ac5_chapter7_slice_traceability_and_preserved_obligations": ac5,
        "diagnostics": diagnostics,
        **invariants_out,
        "invariants": dict(invariants_out),
    }
