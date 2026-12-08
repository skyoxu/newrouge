"""Entrypoint parity inherited runtime lease."""

from __future__ import annotations

from typing import Any


def _inherit_runtime_scope_lease(_owner, root_path, gated_ids, env_path, env_secret, mode, consumer):
    verified_receipt: dict[str, Any] | None = None
    try:
        for tid in gated_ids:
            verified_receipt = _owner.ch6_gate._verify_inherited_lease_receipt(
                root_path,
                tid,
                str(env_path or ""),
                str(env_secret or ""),
            )
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        blocked = {
            "schema_version": _owner.RUNTIME_GATE_SCHEMA,
            "ok": False,
            "admitted": False,
            "legacy_a_passthrough": False,
            "route": "blocked",
            "mode": mode,
            "reason_code": d["reason_code"],
            "public_reason_code": d["reason_code"],
            "reason": f"invalid_parent_lease:{d['reason_code']}",
            "blocked_by": "b_route_chapter6_gate",
            "return_stage": "5",
            "diagnostics": [d],
            **_owner.INVARIANT_FLAGS,
        }
        raise _owner.ch6_gate.Chapter6GateBlockedError(blocked) from err

    recheck = _owner.enforce_runtime_task_gate(root_path, gated_ids, mode=mode, consumer=consumer)
    if not recheck.get("ok"):
        raise _owner.ch6_gate.Chapter6GateBlockedError(recheck)
    parent_scopes = set((verified_receipt or {}).get("scope_ids") or ())
    if not set(recheck.get("scope_ids") or ()).issubset(parent_scopes):
        d = _owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(gated_ids[0]),
            expected=sorted(parent_scopes),
            actual={"scope_ids": recheck.get("scope_ids"), "return_stage": "5"},
            resume_ref=(verified_receipt or {}).get("receipt_rel"),
        )
        raise _owner.ch6_gate.Chapter6GateBlockedError(
            {
                "schema_version": _owner.RUNTIME_GATE_SCHEMA,
                "ok": False,
                "admitted": False,
                "legacy_a_passthrough": False,
                "route": "B",
                "mode": mode,
                "reason_code": _owner.codec.ReasonCode.INPUT_STALE.value,
                "public_reason_code": _owner.codec.ReasonCode.INPUT_STALE.value,
                "reason": "runtime_scope_ids_exceed_parent_lease",
                "blocked_by": "b_route_chapter6_gate",
                "return_stage": "5",
                "diagnostics": [d],
                **_owner.INVARIANT_FLAGS,
            }
        )
    yield {
        "lease_acquired": True,
        "inherited_lease": True,
        "scope_ids": sorted(parent_scopes),
        "uses_global_writer_lock": False,
    }
    return
