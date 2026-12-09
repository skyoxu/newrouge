"""Dual lineage."""

from __future__ import annotations

from _b_route_reward_dual_path_evidence_dual_lineage_commits import _verify_dual_lineage_publication
from pathlib import Path
from typing import Any


def _verify_declared_dual_path_lineage(_owner, diagnostics, lineage, plan_id):
    if lineage.get("plan_id") != plan_id or lineage.get("single_flow_id") != _owner.EXPECTED_FLOW_ID or lineage.get("logical_flow_key") != _owner.EXPECTED_LOGICAL_FLOW_KEY:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            _owner.codec.Stage.CONTENT,
            "dual_path_lineage",
            {"plan_id": plan_id, "single_flow_id": _owner.EXPECTED_FLOW_ID, "logical_flow_key": _owner.EXPECTED_LOGICAL_FLOW_KEY},
            {"plan_id": lineage.get("plan_id"), "single_flow_id": lineage.get("single_flow_id"), "logical_flow_key": lineage.get("logical_flow_key")},
            _owner.EXPECTED_EVIDENCE_PATH,
        ))

    for flag_name, expected_val in (
        ("old_done_covers_new_obligations", False),
        ("synonymous_duplicate_tasks_created", False),
        ("duplicate_apply_used_to_prove_two_paths", False),
    ):
        if lineage.get(flag_name) is not expected_val:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, f"dual_path_lineage.{flag_name}", expected_val, lineage.get(flag_name), _owner.EXPECTED_EVIDENCE_PATH))

    p1 = lineage.get("path_1_zero_task_formal_adoption")
    if not isinstance(p1, dict) or p1.get("operation_id") != "OP-reward-52-adopt-20261126" or p1.get("change_tasks_present_at_adoption") != 0 or p1.get("change_readiness_present_at_adoption") is not False or p1.get("fake_witness_tasks_created") is not False:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "path_1_zero_task_formal_adoption",
            "Story 5.2 OP-reward-52-adopt-20261126 with 0 change Tasks, readiness=false, fake_witness_tasks_created=false",
            p1,
            _owner.EXPECTED_EVIDENCE_PATH,
        ))

    p2 = lineage.get("path_2_mature_flow_incremental_undertaking")
    ops = p2.get("governed_operations") if isinstance(p2, dict) else None
    recorded_ops = {o.get("operation_id") for o in (ops or []) if isinstance(o, dict)}
    required_p2_ops = {
        "OP-reward-53-3c-20261128",
        "OP-reward-53-ch4-20261128",
        "OP-reward-53-s5-20261128",
        "OP-reward-57-ch4-20261130",
        "OP-reward-57-s5-20261130",
    }
    if not required_p2_ops.issubset(recorded_ops):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            "path_2_mature_flow_incremental_undertaking",
            sorted(required_p2_ops),
            sorted(recorded_ops),
            _owner.EXPECTED_EVIDENCE_PATH,
        ))


def _verify_dual_lineage_origins(_owner, diagnostics, plan_id, root, origins_doc):
    origins_by_id: dict[int, dict[str, _owner.Any]] = {}
    if isinstance(origins_doc, dict):
        for rec in origins_doc.get("tasks") or []:
            if isinstance(rec, dict) and type(rec.get("task_id")) is int:
                origins_by_id[rec["task_id"]] = rec
    for tid in (_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID):
        rec = origins_by_id.get(tid)
        prefs = [r.get("entity_id") for r in (rec.get("plan_refs") or []) if isinstance(r, dict)] if isinstance(rec, dict) else []
        brevs = [r.get("revision") for r in (rec.get("binding_refs") or []) if isinstance(r, dict) and r.get("entity_id") == plan_id] if isinstance(rec, dict) else []
        if not (isinstance(rec, dict) and plan_id in prefs and any(type(rv) is int and rv >= 5 for rv in brevs)):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                _owner.codec.Stage.CONTENT,
                f"task_{tid}_origin",
                f"B-route origin for {plan_id} with binding revision >= 5",
                rec,
                "docs/planning/b-route/task-origins.v1.json",
            ))

    # Verify tasks.json preserves legacy tasks and 134/135 without fake witness tasks
    tasks_doc = _owner.reward_core._safe_read_json(root, ".taskmaster/tasks/tasks.json", diagnostics)
    master_tasks = ((tasks_doc or {}).get("master") or {}).get("tasks") if isinstance(tasks_doc, dict) else None
    master_ids: set[int] = set()
    witness_hits: list[int] = []
    if isinstance(master_tasks, list):
        for t in master_tasks:
            if not isinstance(t, dict):
                continue
            raw_id = t.get("id")
            tid = raw_id if type(raw_id) is int else (int(raw_id) if type(raw_id) is str and raw_id.isdigit() else None)
            if tid is not None:
                master_ids.add(tid)
                if tid >= _owner.EXPECTED_PRODUCER_TASK_ID:
                    title_lower = str(t.get("title") or "").lower()
                    if "witness" in title_lower or "placeholder" in title_lower:
                        witness_hits.append(tid)
    missing_tasks = [t for t in (*_owner.EXPECTED_LEGACY_REFERENCE_TASKS, _owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID) if t not in master_ids]
    if missing_tasks or witness_hits:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            ".taskmaster/tasks/tasks.json",
            "preserved legacy [61,83,84,85,114,115,128] + B tasks [134,135] with zero fake witness tasks",
            {"missing_tasks": missing_tasks, "witness_hits": witness_hits},
            ".taskmaster/tasks/tasks.json",
        ))


def _verify_ac2(_owner, root: Path, plan_id: str, evidence: dict[str, Any], catalog_doc: dict[str, Any] | None, origins_doc: dict[str, Any] | None, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    lineage = evidence.get("dual_path_lineage")
    if not isinstance(lineage, dict):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, "dual_path_lineage", "object", type(lineage).__name__, _owner.EXPECTED_EVIDENCE_PATH))
        return {"ok": False}

    _verify_declared_dual_path_lineage(_owner, diagnostics, lineage, plan_id)

    # Verify committed formal records on disk
    commits_verified, bindings_verified = _verify_dual_lineage_publication(
        _owner, diagnostics, plan_id, root, catalog_doc,
    )

    # Verify task-origins.v1.json binds 134/135 to plan_id & rev >= 5
    _verify_dual_lineage_origins(_owner, diagnostics, plan_id, root, origins_doc)

    return {
        "ok": len(diagnostics) == start_len,
        "commits_verified": commits_verified,
        "bindings_verified": bindings_verified,
        "single_flow_id": _owner.EXPECTED_FLOW_ID,
        "preserved_legacy_reference_task_ids": list(_owner.EXPECTED_LEGACY_REFERENCE_TASKS),
        "governed_b_task_ids": [_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID],
    }
