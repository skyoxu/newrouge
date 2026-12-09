"""Offline replay probes."""

from __future__ import annotations

def _verify_repeat_3c_publish_preserves_task_progress(_owner, probes):
    wroot, _, meta = _owner._get_cached_ac5_probe_workspace()
    op_a = "OP-probe-3c-replay"
    audit_doc = _owner.codec.strict_json_loads((wroot / meta["audit_ref"]).read_bytes())
    req_rel = "logs/ci/probe-comp-req.json"
    _owner._write_temp_file(wroot, req_rel, _owner._encode_json_bytes({
        "schema_version": "newrouge.b-route-task-compilation-request.v1",
        "producer": "task_compilation",
        "operation_id": op_a,
        "plan_id": meta["plan_id"],
        "scope_id": meta["scope_id"],
        "audit_ref": _owner._raw_ref_on(wroot, meta["audit_ref"], audit_doc["schema_version"]),
        "preview_ref": _owner._raw_ref_on(wroot, meta["preview_path"], "newrouge.b-route-task-preview.v1"),
        "change_intents_ref": _owner._raw_ref_on(wroot, meta["change_intents_path"], "newrouge.b-route-task-change-intents.v1"),
    }))
    _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot), "--stage", "prepare", "--operation-id", op_a, "--request", req_rel])
    _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot), "--stage", "reserve", "--operation-id", op_a])
    _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot), "--stage", "apply", "--operation-id", op_a])
    _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot), "--stage", "verify", "--operation-id", op_a])
    rc_pub1, pub1 = _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot), "--stage", "publish", "--operation-id", op_a])

    # Lawfully advance Task 2 status in tasks.json to "in-progress" (simulating Chapter 6 execution progress)
    tm_doc = _owner.codec.strict_json_loads((wroot / _owner.TASKS_MASTER_PATH).read_bytes())
    for r in tm_doc["master"]["tasks"]:
        if r["id"] == 2:
            r["status"] = "in-progress"
    _owner._write_temp_file(wroot, _owner.TASKS_MASTER_PATH, _owner.commit_projection.serialized(tm_doc))

    rc_pub2, pub2 = _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot), "--stage", "publish", "--operation-id", op_a])
    tm_after = _owner.codec.strict_json_loads((wroot / _owner.TASKS_MASTER_PATH).read_bytes())
    t2_status = next(r["status"] for r in tm_after["master"]["tasks"] if r["id"] == 2)
    noop_preserved_status = (
        rc_pub1 == 0
        and (pub1 or {}).get("published") is True
        and rc_pub2 == 0
        and (pub2 or {}).get("noop") is True
        and t2_status == "in-progress"
    )
    probes["idempotent_publish_noop_preserves_advanced_status"] = {
        "ok": noop_preserved_status,
        "noop": (pub2 or {}).get("noop"),
        "task_status_after_noop": t2_status,
    }
    return wroot, op_a, tm_after, noop_preserved_status


def _verify_ungoverned_task_definition_change_blocked(_owner, probes, wroot, op_a, tm_after):
    tm_tamper = _owner.copy.deepcopy(tm_after)
    for r in tm_tamper["master"]["tasks"]:
        if r["id"] == 2:
            r["title"] = "UNGOVERNED HAND-EDITED TITLE BYPASSING 3C"
    tm_tamper["master"]["tasks"].append({
        "id": 999,
        "title": "Ungoverned rogue task",
        "description": "Injected directly into tasks.json.",
        "status": "pending",
        "priority": "P1",
        "dependencies": [],
        "subtasks": [],
    })
    _owner._write_temp_file(wroot, _owner.TASKS_MASTER_PATH, _owner.commit_projection.serialized(tm_tamper))
    rc_read_tamper, _ = _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot), "--stage", "read", "--operation-id", op_a])
    orig_999 = _owner.task_resolver.resolve_task_origin(wroot, 999)
    iset_2 = _owner.input_set.resolve_input_set(wroot, 2)
    ungoverned_blocked = (
        rc_read_tamper != 0
        and (orig_999.get("ok") is False or orig_999.get("route") != "B")
        and iset_2.get("valid_input_set") is False
    )
    probes["direct_ungoverned_tasks_json_edit_blocked"] = {
        "ok": ungoverned_blocked,
        "read_rc": rc_read_tamper,
        "rogue_task_route": orig_999.get("route"),
        "tampered_task_valid_input_set": iset_2.get("valid_input_set"),
    }
    return ungoverned_blocked
