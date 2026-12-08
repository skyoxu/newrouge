"""Offline recovery probes."""

from __future__ import annotations

from _b_route_reward_incremental_binding_offline_replay_probes import _verify_repeat_3c_publish_preserves_task_progress
from _b_route_reward_incremental_binding_offline_replay_probes import _verify_ungoverned_task_definition_change_blocked
from pathlib import Path
from typing import Any


def _prepare_interrupted_3c_replay(_owner):
    wroot_b, _, meta_b = _owner._get_cached_ac5_probe_workspace()
    op_b = "OP-probe-3c-recover"
    audit_doc_b = _owner.codec.strict_json_loads((wroot_b / meta_b["audit_ref"]).read_bytes())
    req_rel_b = "logs/ci/probe-comp-req-b.json"
    _owner._write_temp_file(wroot_b, req_rel_b, _owner._encode_json_bytes({
        "schema_version": "newrouge.b-route-task-compilation-request.v1",
        "producer": "task_compilation",
        "operation_id": op_b,
        "plan_id": meta_b["plan_id"],
        "scope_id": meta_b["scope_id"],
        "audit_ref": _owner._raw_ref_on(wroot_b, meta_b["audit_ref"], audit_doc_b["schema_version"]),
        "preview_ref": _owner._raw_ref_on(wroot_b, meta_b["preview_path"], "newrouge.b-route-task-preview.v1"),
        "change_intents_ref": _owner._raw_ref_on(wroot_b, meta_b["change_intents_path"], "newrouge.b-route-task-change-intents.v1"),
    }))
    _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot_b), "--stage", "prepare", "--operation-id", op_b, "--request", req_rel_b])
    _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot_b), "--stage", "reserve", "--operation-id", op_b])

    orig_back_bytes = (wroot_b / _owner.TASKS_BACK_PATH).read_bytes()
    orig_gp_bytes = (wroot_b / _owner.TASKS_GAMEPLAY_PATH).read_bytes()
    _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot_b), "--stage", "apply", "--operation-id", op_b])

    # Simulate crash mid-apply: revert tasks_back.json and tasks_gameplay.json to before-image while commit.json + pending marker exist,
    # and first tamper tasks_back.json to verify strict pre-image check rejects corrupted before-image!
    intent_rel, _ = _owner.commit._paths(op_b)
    intent_path = wroot_b / intent_rel
    intent_obj = _owner.codec.strict_json_loads(intent_path.read_bytes())
    intent_obj["phase"] = "intent"
    intent_sealed = _owner.commit._seal(intent_obj)
    intent_path.write_bytes(_owner.commit_projection.serialized(intent_sealed))

    (wroot_b / _owner.TASKS_BACK_PATH).write_bytes(orig_back_bytes + b"\n")
    (wroot_b / _owner.TASKS_GAMEPLAY_PATH).write_bytes(orig_gp_bytes)
    return wroot_b, op_b, orig_back_bytes


def _verify_tamper_block_and_interrupted_3c_recovery(_owner, probes, wroot_b, op_b, orig_back_bytes):
    bad_back = _owner.codec.strict_json_loads(orig_back_bytes)
    bad_back[0]["title"] = "CORRUPTED BEFORE IMAGE"
    _owner._write_temp_file(wroot_b, _owner.TASKS_BACK_PATH, _owner.commit_projection.serialized(bad_back))
    rc_tamper_rec, _ = _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot_b), "--stage", "recover-inspect", "--operation-id", op_b])

    # Restore exact original before-image on tasks_back.json -> recover-inspect sees partial & recover rolls forward to complete!
    (wroot_b / _owner.TASKS_BACK_PATH).write_bytes(orig_back_bytes)
    rc_insp, insp_doc = _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot_b), "--stage", "recover-inspect", "--operation-id", op_b])
    rc_rec, rec_out = _owner._invoke_cli_json(_owner.comp_cli.main, ["--root", str(wroot_b), "--stage", "recover", "--operation-id", op_b])
    recover_ok = (
        rc_tamper_rec != 0
        and rc_insp == 0
        and (insp_doc or {}).get("physical_state") == "partial"
        and rc_rec == 0
        and (rec_out or {}).get("published") is True
        and (rec_out or {}).get("state") == "complete"
    )
    probes["interrupted_preimage_check_and_recover_rollforward"] = {
        "ok": recover_ok,
        "tampered_before_image_rc": rc_tamper_rec,
        "inspected_physical_state": (insp_doc or {}).get("physical_state"),
        "recover_rc": rc_rec,
        "recovered_state": (rec_out or {}).get("state"),
    }
    return recover_ok


def _summarize_offline_reward_recovery(
    _owner, start_len, diagnostics, probes, noop_preserved_status, ungoverned_blocked, recover_ok,
):
    if not (noop_preserved_status and ungoverned_blocked and recover_ok):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "ac5_replay_recover_probes",
            "idempotent noop preserves live status, interrupted op verifies pre-image & recovers, and ungoverned tasks.json edit blocks",
            probes,
            None,
        ))

    res_ac5 = {
        "ok": len(diagnostics) == start_len,
        "probes": probes,
    }
    if res_ac5["ok"]:
        _owner._CACHED_AC5_PROBE_OUT = _owner.copy.deepcopy(res_ac5)
    return res_ac5


def _raw_ref_on(_owner, root: Path, rel: str, schema_ver: str) -> dict[str, Any]:
    raw = (root / rel).read_bytes()
    return {"path": rel, "schema_version": schema_ver, "raw_digest": _owner.codec.raw_digest(raw)}


def _verify_ac5_replay_recovery_and_ungoverned_edit_block(_owner, include_contract_probes: bool, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    if not include_contract_probes:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "ac5_probes",
            "include_contract_probes=True",
            False,
            None,
        ))
        return {"ok": False}

    if _owner._CACHED_AC5_PROBE_OUT is not None:
        return _owner.copy.deepcopy(_owner._CACHED_AC5_PROBE_OUT)

    probes: dict[str, _owner.Any] = {}

    # Probe A & C: Complete 3C compile -> advance Task 2 status to in-progress -> repeat publish noop=True preserves in-progress -> direct ungoverned tasks.json definition edit blocks!
    wroot, op_a, tm_after, noop_preserved_status = _verify_repeat_3c_publish_preserves_task_progress(
        _owner, probes,
    )

    # Probe C: Direct ungoverned edit to tasks.json bypassing b-route-task-compile -> blocked fail-closed!
    ungoverned_blocked = _verify_ungoverned_task_definition_change_blocked(
        _owner, probes, wroot, op_a, tm_after,
    )

    # Probe B: Interrupted mid-apply operation checks original before-image and rolls forward via recover!
    wroot_b, op_b, orig_back_bytes = _prepare_interrupted_3c_replay(_owner)
    # Tamper content of tasks_back.json so neither before nor after projection matches
    recover_ok = _verify_tamper_block_and_interrupted_3c_recovery(
        _owner, probes, wroot_b, op_b, orig_back_bytes,
    )

    return _summarize_offline_reward_recovery(
        _owner, start_len, diagnostics, probes, noop_preserved_status, ungoverned_blocked, recover_ok,
    )
