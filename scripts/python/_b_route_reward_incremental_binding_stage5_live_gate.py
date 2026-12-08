"""Stage5 live gate."""

from __future__ import annotations

def _observe_live_task_gate_and_readiness(
    _owner, diagnostics, root, iset_summary, iset_ok, old_done_covers_false_all, live_gate_summary, tid,
):
    rc_gate, gate_doc = _owner._invoke_cli_json(
        _owner.ch6_gate_cli.main,
        ["--root", str(root), "--task-id", str(tid)],
    )
    gate_dict = gate_doc if isinstance(gate_doc, dict) else {}
    gate_ok = gate_dict.get("ok") is True
    gate_digest = gate_dict.get("input_set_digest")
    gate_route = gate_dict.get("route")
    valid_iset = bool(gate_ok and type(gate_digest) is str and gate_digest.startswith("sha256:"))
    iset_summary[str(tid)] = {
        "ok": gate_ok,
        "valid_input_set": valid_iset,
        "route": gate_route,
        "input_set_digest": gate_digest,
    }
    if not (gate_ok and valid_iset and gate_route == "B"):
        iset_ok = False

    rdy_on_disk = _owner.codec.strict_json_loads(
        _owner._safe_read_bytes(root, f"logs/ci/chapter5/readiness/task-{tid}.json", allow_logs=True)
    )
    chk_closure_allowed = (
        rdy_on_disk.get("closure_allowed") if isinstance(rdy_on_disk, dict) else None
    )
    rdy_old_done_covers = (
        rdy_on_disk.get("old_done_covers_new_obligations") if isinstance(rdy_on_disk, dict) else None
    )
    if rdy_old_done_covers is not False:
        old_done_covers_false_all = False
    rdy_verdict = gate_dict.get("readiness")
    digest_matches = (
        isinstance(rdy_on_disk, dict)
        and type(rdy_on_disk.get("input_set_digest")) is str
        and rdy_on_disk.get("input_set_digest") == gate_digest
    )
    live_gate_summary[str(tid)] = {
        "readiness_verdict": rdy_verdict,
        "closure_allowed": chk_closure_allowed,
        "old_done_covers_new_obligations": rdy_old_done_covers,
        "input_set_digest_matches": digest_matches,
        "gate_rc": rc_gate,
        "gate_ok": gate_dict.get("ok"),
        "route": gate_route,
        "self_done_required": gate_dict.get("self_done_required"),
    }
    if not (
        rdy_verdict in ("READY", "CONCERNS")
        and chk_closure_allowed is True
        and rdy_old_done_covers is False
        and digest_matches
        and rc_gate == 0
        and gate_ok
        and gate_route == "B"
        and gate_dict.get("self_done_required") is False
    ):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.UNPUBLISHED,
            _owner.codec.Stage.BUNDLE,
            str(tid),
            "valid live Chapter 5 readiness and Chapter 6 gate pass with self_done_required=False",
            live_gate_summary[str(tid)],
            f"logs/ci/chapter5/readiness/task-{tid}.json",
        ))
    return iset_ok, old_done_covers_false_all


def _observe_clean_clone_input_set(
    _owner, root, has_live_readiness, iset_summary, iset_ok, live_gate_summary, tid, live_status,
    iset_by_tid,
):
    if has_live_readiness:
        live_gate_summary[str(tid)] = {
            "skipped_non_pending_status": live_status,
        }
    iset = (
        iset_by_tid[tid]
        if isinstance(iset_by_tid, dict) and tid in iset_by_tid
        else _owner.input_set.resolve_input_set(root, tid)
    )
    iset_summary[str(tid)] = {
        "ok": iset.get("ok"),
        "valid_input_set": iset.get("valid_input_set"),
        "route": iset.get("route"),
        "input_set_digest": iset.get("input_set_digest"),
    }
    if not (iset.get("ok") is True and iset.get("valid_input_set") is True and iset.get("route") == "B"):
        iset_ok = False
    return iset_ok
