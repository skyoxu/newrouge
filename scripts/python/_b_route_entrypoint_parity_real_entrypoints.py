"""Entrypoint parity real entrypoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _recompute_entrypoint_recovery(_owner, entrypoint, consumer, failure_exit_code, root_path, tid, operation, op_rec):
    rec_live = op_rec or _owner.ch6_recovery.evaluate_chapter6_recovery(
        root_path,
        tid,
        operation=operation or entrypoint,
        recommendation_only=True,
        consumer=consumer,
        enforce_durable_stop_loss=False,
    )
    admitted = bool(rec_live.get("ok"))
    route = str(rec_live.get("route") or "blocked")
    is_leg = bool(rec_live.get("legacy_a_passthrough")) or route == "explicit_not_enabled_a"
    return _owner._entrypoint_record(
        entrypoint,
        route=route,
        admitted=admitted,
        reason_code=_owner.codec.ReasonCode.OK.value if admitted else rec_live.get("reason_code"),
        blocked_by=None if admitted else "b_route_chapter6_gate",
        return_stage=None if admitted else rec_live.get("return_stage"),
        applicable_set_digest=None if is_leg else rec_live.get("applicable_set_digest"),
        input_set_digest=None if is_leg else rec_live.get("input_set_digest"),
        scope_ids=[] if is_leg else (rec_live.get("scope_ids") or []),
        live_flags=_owner._inspect_live_fabrication_and_self_done_flags(root_path, tid, rec_live.get("gate_result")),
        route_required=rec_live.get("route_required"),
        extra={f"{entrypoint}_exit_code": 0 if admitted else failure_exit_code, "prior_run_found": False},
    )


def _inspect_live_fabrication_and_self_done_flags(
    _owner,
    root_path: Path,
    tid: int,
    gate_res: dict[str, Any] | None,
) -> dict[str, bool]:
    """Derive fabricated_manifest, fabricated_business_api, and self_done_required from live disk artifacts."""
    self_done_req = bool((gate_res or {}).get("self_done_required", False))
    fabricated_manifest = False
    fabricated_business_api = False

    if not isinstance(gate_res, dict) or gate_res.get("route") != "B":
        return {
            "self_done_required": self_done_req,
            "fabricated_manifest": False,
            "fabricated_business_api": False,
        }

    stage5 = gate_res.get("stage5_summary") if isinstance(gate_res.get("stage5_summary"), dict) else {}
    is_pure_nonflow = stage5.get("mode") == "non_flow" and not bool(stage5.get("has_flow_obligations"))

    for bref in gate_res.get("binding_refs") or []:
        if not isinstance(bref, dict) or not isinstance(bref.get("path"), str):
            continue
        try:
            bpath = _owner.inventory.safe_input(root_path, _owner._norm_rel(bref["path"]), allow_logs=False)
        except (_owner.codec.CodecError, ValueError, OSError):
            continue
        bdoc = _owner._safe_read_json(bpath)
        if not isinstance(bdoc, dict):
            continue
        if bdoc.get("fabricated_manifest") is True:
            fabricated_manifest = True
        if bdoc.get("fabricated_business_api") is True:
            fabricated_business_api = True
        mrefs = bdoc.get("manifest_refs")
        if is_pure_nonflow and isinstance(mrefs, list) and len(mrefs) > 0:
            fabricated_manifest = True
        for mref in mrefs or []:
            mrel = mref.get("path") if isinstance(mref, dict) else (mref if isinstance(mref, str) else None)
            if isinstance(mrel, str) and mrel.strip():
                try:
                    mp = _owner.inventory.safe_input(root_path, _owner._norm_rel(mrel), allow_logs=False)
                    mdoc = _owner._safe_read_json(mp)
                    if isinstance(mdoc, dict) and mdoc.get("fabricated") is True:
                        fabricated_manifest = True
                except (_owner.codec.CodecError, ValueError, OSError):
                    pass
        for crefs_key in ("contract_refs", "part_bindings"):
            for row in bdoc.get(crefs_key) or []:
                if isinstance(row, dict) and (
                    row.get("fabricated") is True or row.get("fabricated_business_api") is True
                ):
                    fabricated_business_api = True

    return {
        "self_done_required": self_done_req,
        "fabricated_manifest": fabricated_manifest,
        "fabricated_business_api": fabricated_business_api,
    }


def _entrypoint_record(
    _owner,
    entrypoint: str,
    *,
    route: str,
    admitted: bool,
    reason_code: str | None,
    blocked_by: str | None,
    return_stage: str | None,
    applicable_set_digest: str | None,
    input_set_digest: str | None,
    scope_ids: list[str] | tuple[str, ...],
    live_flags: dict[str, bool] | None,
    route_required: str | None,
    extra: dict[str, Any] | None,
) -> dict[str, Any]:
    pub_rc, norm_blk, norm_stage, inv = _owner._normalize_public_reason(
        ok=admitted,
        route=route,
        reason_code=reason_code,
        return_stage=return_stage,
        blocked_by=blocked_by,
    )
    flags = live_flags or {}
    row = {
        "entrypoint": entrypoint,
        "route": route,
        "route_required": route_required if route_required is not None else ("B" if route == "B" else None),
        "admitted": bool(admitted),
        "public_reason_code": pub_rc,
        "blocked_by": norm_blk,
        "return_stage": norm_stage,
        "applicable_set_digest": applicable_set_digest,
        "input_set_digest": input_set_digest,
        "scope_ids": sorted(set(str(s) for s in (scope_ids or []) if str(s).strip())),
        "readiness_invalidated": inv,
        "flow_completed": False,
        "default_b_enabled": False,
        "self_done_required": bool(flags.get("self_done_required", False)),
        "fabricated_manifest": bool(flags.get("fabricated_manifest", False)),
        "fabricated_business_api": bool(flags.get("fabricated_business_api", False)),
        **_owner.INVARIANT_FLAGS,
    }
    if extra:
        row.update(extra)
    return row


def _eval_cli_entrypoint(_owner, root_path: Path, tid: int, *, operation: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Invoke real check_b_route_chapter6_gate.main CLI entrypoint."""
    import check_b_route_chapter6_gate as gate_cli

    argv = ["--root", str(root_path), "--task-id", str(tid), "--enforce-eligibility"]
    if operation is not None:
        argv.extend(["--operation", operation])
    buf = _owner.io.StringIO()
    with _owner.redirect_stdout(buf):
        rc = gate_cli.main(argv)
    raw_out = buf.getvalue().strip()
    cli_payload = _owner.codec.strict_json_loads(raw_out.splitlines()[-1]) if raw_out else {"ok": False, "route": "blocked"}
    admitted = (rc == 0) and bool(cli_payload.get("ok"))
    route = str(cli_payload.get("route") or "blocked")
    is_legacy = bool(cli_payload.get("legacy_a_passthrough")) or route == "explicit_not_enabled_a"
    scopes = [] if is_legacy else list(cli_payload.get("scope_ids") or [])
    live_flags = _owner._inspect_live_fabrication_and_self_done_flags(root_path, tid, cli_payload)
    row = _owner._entrypoint_record(
        "cli",
        route=route,
        admitted=admitted,
        reason_code=_owner.codec.ReasonCode.OK.value if admitted else cli_payload.get("reason_code"),
        blocked_by=None if admitted else "b_route_chapter6_gate",
        return_stage=None if admitted else cli_payload.get("return_stage"),
        applicable_set_digest=None if is_legacy else cli_payload.get("applicable_set_digest"),
        input_set_digest=None if is_legacy else cli_payload.get("input_set_digest"),
        scope_ids=scopes,
        live_flags=live_flags,
        route_required=cli_payload.get("route_required"),
        extra={"cli_exit_code": rc},
    )
    return row, cli_payload


def _eval_direct_entrypoint(_owner, root_path: Path, tid: int, *, operation: str | None) -> dict[str, Any]:
    """Invoke real direct underlying Chapter 6 consumers (lane + review pipeline + needs-fix-fast)."""
    lane_gate = _owner.ch6_gate.enforce_internal_script_gate(
        root_path,
        tid,
        consumer="run_single_task_chapter6_lane",
        operation=operation,
    )
    review_gate = _owner.ch6_gate.enforce_internal_script_gate(
        root_path,
        tid,
        consumer="sc-review-pipeline",
        operation=operation,
    )
    nf_gate = _owner.ch6_gate.enforce_internal_script_gate(
        root_path,
        tid,
        consumer="llm_review_needs_fix_fast",
        operation=operation,
    )
    direct_consumers = {
        "run_single_task_chapter6_lane": bool(lane_gate.get("ok")),
        "sc_review_pipeline": bool(review_gate.get("ok")),
        "llm_review_needs_fix_fast": bool(nf_gate.get("ok")),
    }
    admitted = all(direct_consumers.values())
    primary = lane_gate if not lane_gate.get("ok") else (review_gate if not review_gate.get("ok") else nf_gate)
    route = str(primary.get("route") or "blocked")
    is_legacy = bool(primary.get("legacy_a_passthrough")) or route == "explicit_not_enabled_a"
    scopes = [] if is_legacy else list(primary.get("scope_ids") or [])
    live_flags = _owner._inspect_live_fabrication_and_self_done_flags(root_path, tid, primary)
    return _owner._entrypoint_record(
        "direct",
        route=route,
        admitted=admitted,
        reason_code=_owner.codec.ReasonCode.OK.value if admitted else primary.get("reason_code"),
        blocked_by=None if admitted else "b_route_chapter6_gate",
        return_stage=None if admitted else primary.get("return_stage"),
        applicable_set_digest=None if is_legacy else primary.get("applicable_set_digest"),
        input_set_digest=None if is_legacy else primary.get("input_set_digest"),
        scope_ids=scopes,
        live_flags=live_flags,
        route_required=primary.get("route_required"),
        extra={"direct_consumers": direct_consumers},
    )
