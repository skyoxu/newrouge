"""Revocation direct enforcement."""

from __future__ import annotations

from typing import Any


def _check_revoked_operation_routes_and_read_aliases(_owner, root_path, sample_a, checks):
    orig_write = _owner.task_resolver.resolve_task_origin(root_path, sample_a, operation="run-single-task-chapter6")
    orig_impl = _owner.task_resolver.resolve_task_origin(root_path, sample_a, operation="implement")
    orig_resume_alias = _owner.task_resolver.resolve_task_origin(root_path, sample_a, operation="resume")
    orig_route_alias = _owner.task_resolver.resolve_task_origin(root_path, sample_a, operation="route")
    impl_diags = list(orig_impl.get("diagnostics") or [])
    explicit_revoked = any(
        isinstance(d, dict)
        and isinstance(d.get("actual"), dict)
        and d["actual"].get("a_write_allowed") is False
        for d in impl_diags
    )
    def _ro_alias_not_revocation_blocked(res_obj: dict[str, Any]) -> bool:
        if res_obj.get("ok") and res_obj.get("route") == "A":
            return True
        diags = list(res_obj.get("diagnostics") or [])
        return bool(diags) and all(d.get("reason_code") != _owner.codec.ReasonCode.CONFLICT.value for d in diags if isinstance(d, dict))

    checks["task_resolver_rejects_a_write"] = {
        "ok": (
            (not orig_write.get("ok"))
            and orig_write.get("route") == "blocked"
            and orig_write.get("route_required") == "B"
            and _ro_alias_not_revocation_blocked(orig_resume_alias)
            and _ro_alias_not_revocation_blocked(orig_route_alias)
        ),
        "route": orig_write.get("route"),
        "route_required": orig_write.get("route_required"),
    }
    checks["task_resolver_explicit_a_write_allowed_false"] = {
        "ok": (not orig_impl.get("ok")) and orig_impl.get("route") == "blocked" and explicit_revoked,
        "route": orig_impl.get("route"),
        "explicit_a_write_allowed_false": explicit_revoked,
    }


def _check_revoked_gate_and_entrypoint_parity(_owner, root_path, sample_a, checks):
    gate_write = _owner.ch6_gate.evaluate_chapter6_gate(root_path, sample_a, operation="run-single-task-chapter6")
    gate_none = _owner.ch6_gate.evaluate_chapter6_gate(root_path, sample_a, operation=None)
    status_guard_blocked = False
    try:
        _owner.ch6_gate.validate_taskmaster_status_write_guard(root_path, sample_a, "done")
    except _owner.codec.CodecError as sg_err:
        status_guard_blocked = sg_err.diagnostic.reason_code == _owner.codec.ReasonCode.CONFLICT
    checks["chapter6_gate_rejects_a_write"] = {
        "ok": (
            (not gate_write.get("execution_allowed"))
            and gate_write.get("route") == "blocked"
            and (not gate_none.get("execution_allowed"))
            and gate_none.get("route") == "blocked"
            and status_guard_blocked
        ),
        "route": gate_write.get("route"),
        "reason": gate_write.get("reason"),
        "status_write_guard_blocked": status_guard_blocked,
    }

    # 3. Entrypoint parity (page trigger) rejects A write execution.
    parity_write = _owner.entrypoint_parity.handle_page_b_route_trigger(
        root_path,
        {"action": "execute", "task_id": sample_a, "operation": "run-single-task-chapter6"},
    )
    checks["entrypoint_parity_rejects_a_write"] = {
        "ok": (not parity_write.get("execution_allowed")) and parity_write.get("route") == "blocked",
        "route": parity_write.get("route"),
        "reason": parity_write.get("reason"),
    }
