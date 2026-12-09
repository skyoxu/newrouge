"""Continue origin sources."""

from __future__ import annotations

from typing import Any


def _read_continue_origins_and_sources(_owner, diagnostics, sources, root, plan_id):
    origins = _owner.reward_core._safe_read_json(root, "docs/planning/b-route/task-origins.v1.json", diagnostics)
    _owner.reward_core._safe_read_json(root, "docs/planning/b-route/catalog.v1.json", diagnostics)
    _owner.reward_core._safe_read_json(root, "docs/planning/b-route/policy.v1.json", diagnostics)
    _owner.reward_core._safe_read_json(root, f"docs/planning/b-route/plans/{plan_id}/1.json", diagnostics)
    _owner.reward_core._safe_read_json(root, f"docs/planning/b-route/bindings/{plan_id}/3.json", diagnostics)

    origins_by_id: dict[int, dict[str, _owner.Any]] = {}
    if isinstance(origins, dict):
        for rec in origins.get("tasks") or []:
            if isinstance(rec, dict) and isinstance(rec.get("task_id"), int):
                origins_by_id[rec["task_id"]] = rec
    verified_task_origins: list[int] = []
    for tid in (_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID):
        rec = origins_by_id.get(tid)
        plan_refs = [r.get("entity_id") for r in (rec.get("plan_refs") or []) if isinstance(r, dict)] if isinstance(rec, dict) else []
        bind_revs = [r.get("revision") for r in (rec.get("binding_refs") or []) if isinstance(r, dict) and r.get("entity_id") == plan_id] if isinstance(rec, dict) else []
        if isinstance(rec, dict) and plan_id in plan_refs and any(type(rv) is int and rv >= 3 for rv in bind_revs):
            verified_task_origins.append(tid)
        else:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.MAPPING_MISMATCH, _owner.codec.Stage.CONTENT, f"task_{tid}_origin", f"B-route origin with plan {plan_id} and binding rev >= 3", rec, "docs/planning/b-route/task-origins.v1.json"))

    adr_text = _owner.reward_core._safe_read_text(root, _owner.ADR_0032_PATH, diagnostics)
    adr_ok = bool(adr_text and "ADR-0032" in adr_text)
    if not adr_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.ADR_0032_PATH, "ADR-0032 save/resume determinism authority", "missing_or_empty", _owner.ADR_0032_PATH))

    for rel in (
        _owner.reward_core.REWARD_STATE_OWNER_PATH,
        _owner.reward_core.REWARD_COMMAND_SERVICE_PATH,
        _owner.reward_adapter.SESSION_BRIDGE_PATH,
        _owner.reward_adapter.THIN_ADAPTER_PATH,
        _owner.MAIN_MENU_CS_PATH,
        _owner.reward_adapter.MAIN_GD_PATH,
        _owner.reward_adapter.REWARD_GD_PATH,
    ):
        txt = _owner.reward_core._safe_read_text(root, rel, diagnostics)
        if txt is not None:
            sources[rel] = txt
    return verified_task_origins, adr_ok
