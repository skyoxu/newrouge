"""Dual input authorities."""

from __future__ import annotations

from typing import Any


def _read_dual_governance_and_receipts(
    _owner, root_resolved, diagnostics, norm_ev, evidence_doc, scope_report, receipts,
):
    catalog_doc = _owner.reward_core._safe_read_json(root_resolved, "docs/planning/b-route/catalog.v1.json", diagnostics)
    policy_doc = _owner.reward_core._safe_read_json(root_resolved, "docs/planning/b-route/policy.v1.json", diagnostics)
    origins_doc = _owner.reward_core._safe_read_json(root_resolved, "docs/planning/b-route/task-origins.v1.json", diagnostics)

    loaded_scope: tuple[str, dict[str, _owner.Any]] | None = None
    if scope_report is not None:
        sc_norm, sc_doc = _owner._resolve_optional_log_json(root_resolved, scope_report, "scope_report", diagnostics)
        if isinstance(sc_doc, dict):
            loaded_scope = (sc_norm, sc_doc)

    loaded_receipts: list[tuple[str, dict[str, _owner.Any]]] = []
    for idx, rec_arg in enumerate(receipts):
        rec_norm, rec_doc = _owner._resolve_optional_log_json(root_resolved, rec_arg, f"receipt[{idx}]", diagnostics)
        if isinstance(rec_doc, dict):
            loaded_receipts.append((rec_norm, rec_doc))

    ev_safe = evidence_doc if isinstance(evidence_doc, dict) else {}
    ev_invariants = ev_safe.get("invariants")
    if not isinstance(ev_invariants, dict):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SCHEMA_MISMATCH,
            _owner.codec.Stage.CONTENT,
            "invariants",
            "dict of required Story 5.7 invariant flags",
            type(ev_invariants).__name__,
            norm_ev,
        ))
    else:
        for inv_key, inv_exp in (
            ("publish_pointer_mutated", False),
            ("protocol_fixture_only", False),
            ("windows_os_proves_os_mouse_input", False),
            ("runtime_verified", True),
            ("automated_flow_passed", True),
            ("manual_pending", True),
            ("flow_completed", False),
            ("cumulative_full_mvg_completed", False),
            ("a_write_compatibility_retired", False),
            ("second_state_machine_created", False),
            ("speed_or_cost_gate_used", False),
        ):
            if ev_invariants.get(inv_key) is not inv_exp:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.CONTENT,
                    f"invariants.{inv_key}",
                    inv_exp,
                    ev_invariants.get(inv_key),
                    norm_ev,
                ))
        if "speedup_or_cost_gate_enforced" in ev_invariants and ev_invariants.get("speedup_or_cost_gate_enforced") is not False:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "invariants.speedup_or_cost_gate_enforced",
                False,
                ev_invariants.get("speedup_or_cost_gate_enforced"),
                norm_ev,
            ))
    return catalog_doc, policy_doc, origins_doc, loaded_scope, loaded_receipts, ev_safe, ev_invariants
