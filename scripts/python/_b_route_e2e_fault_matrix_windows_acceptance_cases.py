"""Windows acceptance cases."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _run_windows_apply_case(_owner, ws, op_id):
    rc_app_crash, _, _ = _owner._run_stage_child(ws, action="apply", op_id=op_id, crash_at="after_target:0")
    readers_app = _owner._ac1_check_readers_block_partial(ws, probe_label="ac1_partial_apply_probe")
    env_doc = _owner.journal.read_operation(ws, operation_id=op_id)
    first_target_rel = env_doc["frozen"]["targets"][0]["path"]
    first_target_orig = (ws / first_target_rel).read_bytes()
    human_edit_bytes = b'{"human_post_edit":"must_preserve_exact_bytes"}\n'
    (ws / first_target_rel).write_bytes(human_edit_bytes)
    pe_diag: dict[str, _owner.Any] | None = None
    try:
        _owner.commit.recover(ws, operation_id=op_id)
    except _owner.codec.CodecError as err:
        pe_diag = err.diagnostic.to_dict()
    post_edit_preserved = (
        _owner._is_valid_six_field_diag(pe_diag)
        and (ws / first_target_rel).read_bytes() == human_edit_bytes
    )
    (ws / first_target_rel).write_bytes(first_target_orig)
    app_rec_out = _owner.commit.recover(ws, operation_id=op_id)
    app_committed = _owner.commit.read_committed(ws)
    app_ok = (
        rc_app_crash == 73
        and readers_app["all_blocked"]
        and post_edit_preserved
        and bool(app_rec_out.get("published"))
        and bool(app_committed.get("formal_adoption"))
        and _owner._ac1_check_live_statuses_preserved(ws)
    )
    return {
        "ok": app_ok,
        "crash_rc": rc_app_crash,
        "readers_blocked_partial": readers_app["read_committed_blocked"],
        "projection_saw_pending": readers_app["projection_pending_or_blocked"],
        "page_pending_nonempty": readers_app["page_pending_nonempty"],
        "page_action_blocked_partial": readers_app["page_action_blocked"],
        "chapter6_gate_blocked_partial": readers_app["chapter6_gate_blocked"],
        "post_edit_preserved": post_edit_preserved,
        "recovered_published": bool(app_rec_out.get("published")),
        "live_task_statuses_preserved": _owner._ac1_check_live_statuses_preserved(ws),
    }


def _run_windows_verify_case(_owner, ws, op_id):
    _owner.commit.execute(ws, operation_id=op_id, stage="apply")
    rc_ver_crash, _, _ = _owner._run_stage_child(ws, action="verify", op_id=op_id, crash_at="receipt_durable")
    readers_ver = _owner._ac1_check_readers_block_partial(ws, probe_label="ac1_partial_verify_probe")
    intent_rel, _pending_rel = _owner.commit._paths(op_id)
    intent_orig = (ws / intent_rel).read_bytes()
    corrupt_bytes = b'{"truncated_corrupt_journal":'
    (ws / intent_rel).write_bytes(corrupt_bytes)
    corrupt_diag: dict[str, _owner.Any] | None = None
    try:
        _owner.commit.recover(ws, operation_id=op_id)
    except _owner.codec.CodecError as err:
        corrupt_diag = err.diagnostic.to_dict()
    corrupt_blocked = (
        _owner._is_valid_six_field_diag(corrupt_diag)
        and (ws / intent_rel).read_bytes() == corrupt_bytes
    )
    (ws / intent_rel).write_bytes(intent_orig)
    ver_rec_out = _owner.commit.recover(ws, operation_id=op_id)
    ver_ok = (
        rc_ver_crash == 73
        and readers_ver["all_blocked"]
        and corrupt_blocked
        and bool(ver_rec_out.get("published"))
        and _owner._ac1_check_live_statuses_preserved(ws)
    )
    return {
        "ok": ver_ok,
        "crash_rc": rc_ver_crash,
        "receipt_not_publication": readers_ver["read_committed_blocked"],
        "page_pending_nonempty": readers_ver["page_pending_nonempty"],
        "page_action_blocked_partial": readers_ver["page_action_blocked"],
        "chapter6_gate_blocked_partial": readers_ver["chapter6_gate_blocked"],
        "corrupt_journal_blocked_no_silent_repair": corrupt_blocked,
        "recovered_published": bool(ver_rec_out.get("published")),
        "live_task_statuses_preserved": _owner._ac1_check_live_statuses_preserved(ws),
    }


def _run_windows_publish_case(_owner, ws, op_id):
    _owner.commit.execute(ws, operation_id=op_id, stage="apply")
    _owner.commit.execute(ws, operation_id=op_id, stage="verify")
    rc_pub_crash, _, _ = _owner._run_stage_child(ws, action="publish", op_id=op_id, crash_at="before_pending_cleanup")
    catalog_before_cleanup = (ws / _owner.records.CATALOG_PATH).read_bytes()
    readers_pub = _owner._ac1_check_readers_block_partial(ws, probe_label="ac1_partial_publish_probe")
    pub_rec_out = _owner.commit.recover(ws, operation_id=op_id)
    catalog_after_cleanup = (ws / _owner.records.CATALOG_PATH).read_bytes()
    pub_committed = _owner.commit.read_committed(ws)
    pub_ok = (
        rc_pub_crash == 73
        and readers_pub["all_blocked"]
        and bool(pub_rec_out.get("published"))
        and catalog_before_cleanup == catalog_after_cleanup
        and bool(pub_committed.get("formal_adoption"))
        and _owner._ac1_check_live_statuses_preserved(ws)
    )
    return {
        "ok": pub_ok,
        "crash_rc": rc_pub_crash,
        "uncleaned_pending_blocked_consumption": readers_pub["read_committed_blocked"],
        "page_pending_nonempty": readers_pub["page_pending_nonempty"],
        "page_action_blocked_partial": readers_pub["page_action_blocked"],
        "chapter6_gate_blocked_partial": readers_pub["chapter6_gate_blocked"],
        "catalog_bytes_preserved_across_cleanup": catalog_before_cleanup == catalog_after_cleanup,
        "recovered_published": bool(pub_rec_out.get("published")),
        "live_task_statuses_preserved": _owner._ac1_check_live_statuses_preserved(ws),
    }


def _run_windows_recover_case(_owner, ws, op_id, req_rel):
    rc_pre_crash, _, _ = _owner._run_stage_child(ws, action="apply", op_id=op_id, crash_at="after_target:0")
    rc_rec_crash, _, _ = _owner._run_stage_child(ws, action="recover", op_id=op_id, crash_at="receipt_durable")
    readers_mid_rec = _owner._ac1_check_readers_block_partial(ws, probe_label="ac1_partial_recover_probe")
    rc_rec_ok, rec_ok_out, _ = _owner._run_stage_child(ws, action="recover", op_id=op_id)
    formal_before_noop = _owner._snapshot_tree_bytes(ws, ("docs/planning/b-route", ".taskmaster/tasks"))
    rec_noop_out = _owner.commit.recover(ws, operation_id=op_id)
    formal_after_noop = _owner._snapshot_tree_bytes(ws, ("docs/planning/b-route", ".taskmaster/tasks"))
    req_doc = _owner._read_json(ws, req_rel)
    mutated_after = _owner.copy.deepcopy(req_doc)
    mutated_after["reason"] = "Mutated Stage-4 request payload after completion."
    mut_after_rel = "logs/ci/test-inputs/ch4-request-mutated-after.json"
    _owner._put_json(ws, mut_after_rel, mutated_after)
    after_mut_diag: dict[str, _owner.Any] | None = None
    try:
        _owner.ch4_binding.prepare(ws, operation_id=op_id, request_ref=mut_after_rel)
    except _owner.codec.CodecError as err:
        after_mut_diag = err.diagnostic.to_dict()
    rec_stage_ok = (
        rc_pre_crash == 73
        and rc_rec_crash == 73
        and readers_mid_rec["all_blocked"]
        and rc_rec_ok == 0
        and bool((rec_ok_out or {}).get("published"))
        and bool(rec_noop_out.get("noop"))
        and formal_before_noop == formal_after_noop
        and _owner._is_valid_six_field_diag(after_mut_diag)
        and (after_mut_diag or {}).get("reason_code") == _owner.codec.ReasonCode.CONFLICT.value
        and _owner._ac1_check_live_statuses_preserved(ws)
    )
    return {
        "ok": rec_stage_ok,
        "mid_recover_crash_rc": rc_rec_crash,
        "mid_recover_blocked_mixed_read": readers_mid_rec["read_committed_blocked"],
        "page_pending_nonempty": readers_mid_rec["page_pending_nonempty"],
        "page_action_blocked_partial": readers_mid_rec["page_action_blocked"],
        "chapter6_gate_blocked_partial": readers_mid_rec["chapter6_gate_blocked"],
        "restart_published": bool((rec_ok_out or {}).get("published")),
        "idempotent_noop": bool(rec_noop_out.get("noop")),
        "noop_bytes_unchanged": formal_before_noop == formal_after_noop,
        "post_complete_same_id_mutated_conflict": (after_mut_diag or {}).get("reason_code") == _owner.codec.ReasonCode.CONFLICT.value,
        "live_task_statuses_preserved": _owner._ac1_check_live_statuses_preserved(ws),
    }


def _ac1_check_live_statuses_preserved(_owner, ws: Path) -> bool:
    master = _owner._read_json(ws, ".taskmaster/tasks/tasks.json")
    by_id = {int(t["id"]): t.get("status") for t in master["master"]["tasks"]}
    return by_id.get(101) == "done" and by_id.get(102) == "in-progress"


def _ac1_check_readers_block_partial(_owner, ws: Path, *, probe_label: str) -> dict[str, Any]:
    read_blocked = False
    read_diag: dict[str, _owner.Any] | None = None
    try:
        _owner.commit.read_committed(ws)
    except _owner.codec.CodecError as err:
        read_diag = err.diagnostic.to_dict()
        read_blocked = _owner._is_valid_six_field_diag(read_diag)
    gate_res = _owner.ch6_gate.evaluate_chapter6_gate(ws, 101, consumer=probe_label, lock_mode="none")
    gate_diags = gate_res.get("diagnostics") or []
    gate_blocked = (
        (not gate_res.get("ok"))
        and gate_res.get("reason_code") in (_owner.codec.ReasonCode.PENDING.value, _owner.codec.ReasonCode.CONFLICT.value)
        and bool(gate_diags)
        and all(_owner._is_valid_six_field_diag(d) for d in gate_diags)
    )
    proj = _owner.knowledge_projection.build_b_route_knowledge_projection(ws, mode="workspace_preview")
    page_state = _owner.planning_page.inspect_planning_page_state(ws, mode="workspace_preview")
    page_act = _owner.planning_page.execute_planning_page_action(
        ws,
        {"action": "chapter6", "sub_action": "gate", "task_id": 101, "mode": "workspace_preview", "recommendation_only": True},
    )
    proj_pending_or_blocked = (not proj.get("ok")) or bool(proj.get("pending_operations"))
    page_pending_nonempty = bool(page_state.get("pending_operations"))
    page_act_blocked = (
        (not page_act.get("ok"))
        and page_act.get("reason_code") in (_owner.codec.ReasonCode.PENDING.value, _owner.codec.ReasonCode.CONFLICT.value)
    )
    return {
        "read_committed_blocked": read_blocked,
        "read_diag": read_diag,
        "chapter6_gate_blocked": gate_blocked,
        "chapter6_gate_reason_code": gate_res.get("reason_code"),
        "projection_pending_or_blocked": proj_pending_or_blocked,
        "page_pending_nonempty": page_pending_nonempty,
        "page_action_blocked": page_act_blocked,
        "all_blocked": (
            read_blocked
            and gate_blocked
            and proj_pending_or_blocked
            and page_pending_nonempty
            and page_act_blocked
        ),
    }


def _ac1_run_post_reserve_stage(_owner, stage_name: str, ws: Path, op_id: str, req_rel: str) -> dict[str, Any]:
    if stage_name == "apply":
        return _run_windows_apply_case(_owner, ws, op_id)

    if stage_name == "verify":
        return _run_windows_verify_case(_owner, ws, op_id)

    if stage_name == "publish":
        return _run_windows_publish_case(_owner, ws, op_id)

    if stage_name == "recover":
        return _run_windows_recover_case(_owner, ws, op_id, req_rel)

    raise ValueError(f"unsupported AC-1 stage: {stage_name}")
