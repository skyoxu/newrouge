"""Adapter origin inputs."""

from __future__ import annotations

def _verify_adapter_thin_gameplay_origin(_owner, diagnostics, root, plan_id):
    catalog = _owner.reward_core._safe_read_json(root, "docs/planning/b-route/catalog.v1.json", diagnostics)
    policy = _owner.reward_core._safe_read_json(root, "docs/planning/b-route/policy.v1.json", diagnostics)
    origins = _owner.reward_core._safe_read_json(root, "docs/planning/b-route/task-origins.v1.json", diagnostics)
    plan_doc = _owner.reward_core._safe_read_json(root, f"docs/planning/b-route/plans/{plan_id}/1.json", diagnostics)
    binding2 = _owner.reward_core._safe_read_json(root, f"docs/planning/b-route/bindings/{plan_id}/2.json", diagnostics)
    binding3 = _owner.reward_core._safe_read_json(root, f"docs/planning/b-route/bindings/{plan_id}/3.json", diagnostics)
    tasks_master = _owner.reward_core._safe_read_json(root, ".taskmaster/tasks/tasks.json", diagnostics)
    tasks_gameplay = None
    try:
        raw_gp = _owner.reward_core._safe_read_bytes(root, ".taskmaster/tasks/tasks_gameplay.json")
        parsed_gp = _owner.codec.strict_json_loads(raw_gp)
        if isinstance(parsed_gp, list):
            tasks_gameplay = parsed_gp
        else:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, ".taskmaster/tasks/tasks_gameplay.json", "JSON array", type(parsed_gp).__name__, ".taskmaster/tasks/tasks_gameplay.json"))
    except (OSError, ValueError, _owner.codec.CodecError) as exc:
        diagnostics.append(_owner._diag(_owner.reward_core._classify_read_exc(exc), _owner.codec.Stage.PATH, ".taskmaster/tasks/tasks_gameplay.json", "readable tasks_gameplay.json", str(exc)[:200], ".taskmaster/tasks/tasks_gameplay.json"))

    # Origin & Task 135 / GM-0235 verification
    origin_entry = None
    if isinstance(origins, dict):
        for rec in origins.get("tasks") or []:
            if isinstance(rec, dict) and rec.get("task_id") == _owner.EXPECTED_CONSUMER_TASK_ID:
                origin_entry = rec
                break
    origin_plan_ids = [
        ref.get("entity_id")
        for ref in (origin_entry.get("plan_refs") or [])
        if isinstance(ref, dict)
    ] if isinstance(origin_entry, dict) else []
    origin_binding_revs = [
        ref.get("revision")
        for ref in (origin_entry.get("binding_refs") or [])
        if isinstance(ref, dict) and ref.get("entity_id") == plan_id
    ] if isinstance(origin_entry, dict) else []
    origin_ok = isinstance(origin_entry, dict) and plan_id in origin_plan_ids and any(type(rv) is int and rv >= 3 for rv in origin_binding_revs)
    if not origin_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.MAPPING_MISMATCH, _owner.codec.Stage.CONTENT, "task_135_origin", f"B-route origin with plan_refs={plan_id} and binding revision >= 3", origin_entry, "docs/planning/b-route/task-origins.v1.json"))

    gp_task = next((t for t in (tasks_gameplay or []) if isinstance(t, dict) and t.get("taskmaster_id") == _owner.EXPECTED_CONSUMER_TASK_ID), None)
    gp_ok = isinstance(gp_task, dict) and gp_task.get("id") == _owner.EXPECTED_BUSINESS_ID and gp_task.get("layer") == "adapter" and "consumer" in (gp_task.get("labels") or [])
    if not gp_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.MAPPING_MISMATCH, _owner.codec.Stage.CONTENT, _owner.EXPECTED_BUSINESS_ID, "taskmaster_id=135, layer=adapter, consumer label", gp_task and gp_task.get("id"), ".taskmaster/tasks/tasks_gameplay.json"))
    return catalog, policy, plan_doc, binding2, binding3, tasks_master, origin_ok, gp_task
