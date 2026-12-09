"""Entrypoint parity evaluate inputs."""

from __future__ import annotations

from pathlib import Path


def _validate_parity_arguments(_owner, root, task_id, operation, started):
    validated_tid: int | None = None
    validated_op: str | None = None
    try:
        root_path = _owner.task_resolver._validate_root(Path(root))
        validated_tid = _owner.ch6_gate.parse_strict_task_id(task_id)
        validated_op = _owner.task_resolver._validate_operation(operation)
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        if d.get("entity_id") is None and validated_tid is not None:
            d["entity_id"] = str(validated_tid)
        return None, {
            "schema_version": _owner.SCHEMA,
            "ok": False,
            "parity_ok": False,
            "task_id": validated_tid,
            "operation": validated_op,
            "route": "blocked",
            "admitted": False,
            "public_reason_code": d["reason_code"],
            "reason_code": d["reason_code"],
            "blocked_by": "b_route_chapter6_gate",
            "return_stage": "5",
            "applicable_set_digest": None,
            "input_set_digest": None,
            "scope_ids": [],
            "readiness_invalidated": True,
            "entrypoints": {},
            "mismatches": [],
            "flow_completed": False,
            "self_done_required": False,
            "report_path": None,
            "diagnostics": [d],
            "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
            **_owner.INVARIANT_FLAGS,
        }
    return (root_path, validated_tid, validated_op), None


def _observe_live_entrypoints(_owner, root_path, validated_tid, validated_op):
    cli_row, cli_payload = _owner._eval_cli_entrypoint(root_path, validated_tid, operation=validated_op)

    # 2. Direct underlying entrypoint (real enforce_internal_script_gate across lane + sc consumers)
    direct_row = _owner._eval_direct_entrypoint(root_path, validated_tid, operation=validated_op)

    # 3. Resume entrypoint (real resume_task.build_resume_payload)
    resume_row = _owner._eval_resume_entrypoint(root_path, validated_tid, operation=validated_op)

    # 4. Route entrypoint (real chapter6_route.route_chapter6)
    route_row = _owner._eval_route_entrypoint(root_path, validated_tid, operation=validated_op)

    # 5. Page entrypoint (real handle_page_b_route_trigger in preview/read-only gate mode)
    page_res = _owner.handle_page_b_route_trigger(
        root_path,
        {
            "action": "gate",
            "task_id": validated_tid,
            "mode": "main",
            "preview": True,
            "operation": validated_op,
        },
    )
    page_flags = _owner._inspect_live_fabrication_and_self_done_flags(
        root_path,
        validated_tid,
        page_res.get("gate_result"),
    )
    page_row = _owner._entrypoint_record(
        "page",
        route=str(page_res.get("route") or "blocked"),
        admitted=bool(page_res.get("admitted")),
        reason_code=page_res.get("public_reason_code"),
        blocked_by=page_res.get("blocked_by"),
        return_stage=page_res.get("return_stage"),
        applicable_set_digest=page_res.get("applicable_set_digest"),
        input_set_digest=page_res.get("input_set_digest"),
        scope_ids=page_res.get("scope_ids") or [],
        live_flags=page_flags,
        route_required=page_res.get("route_required"),
        extra={
            "page_trigger_admitted": bool(page_res.get("admitted")),
            "publication_pointers_preserved": bool(page_res.get("publication_pointers_preserved")),
        },
    )

    entrypoints = {
        "cli": cli_row,
        "direct": direct_row,
        "resume": resume_row,
        "route": route_row,
        "page": page_row,
    }
    return entrypoints, cli_payload
