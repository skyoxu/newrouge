"""Exit pending operation state."""

from __future__ import annotations

from typing import Any


def _inspect_exit_pending_index(_owner, diagnostics, root_path):
    pending_state_unknown = False
    active_pending_ops: list[dict[str, _owner.Any]] = []
    unresolved_legacy_journals: list[dict[str, _owner.Any]] = []
    pending_index_raw, pending_index_err = _owner._safe_read_bytes(
        root_path, f"{_owner.op_scope.STORE}/pending.json", optional=True,
    )
    if pending_index_err is not None:
        pending_state_unknown = True
        diagnostics.append(pending_index_err)
    try:
        raw_active = _owner.journal.active_operation_inventory(root_path)
        for op in raw_active:
            op_id = op.get("operation_id")
            frozen = op.get("frozen") if isinstance(op.get("frozen"), dict) else {}
            active_pending_ops.append({
                "operation_id": op_id,
                "state": op.get("state"),
                "schema_version": op.get("schema_version"),
                "scope_ids": sorted(frozen.get("scope_ids") or []),
                "frozen_digest": op.get("frozen_digest"),
                "next_governance_entrypoint": "b-route-adoption",
            })
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.PENDING,
                _owner.codec.Stage.BUNDLE,
                str(op_id),
                "zero unresolved active B-route pending operations",
                {"state": op.get("state"), "scope_ids": sorted(frozen.get("scope_ids") or [])},
                f"{_owner.op_scope.STORE}/pending.json",
            ))
    except _owner.codec.CodecError as exc:
        pending_state_unknown = True
        diagnostics.append(exc.diagnostic.to_dict())
    except (OSError, ValueError) as exc:
        pending_state_unknown = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.BUNDLE,
            "active_operation_inventory",
            "readable active operation inventory",
            str(exc)[:200],
            f"{_owner.op_scope.STORE}/pending.json",
        ))
    return pending_state_unknown, active_pending_ops, unresolved_legacy_journals, pending_index_raw


def _inspect_legacy_journals_and_digest(
    _owner, diagnostics, root_path, pending_state_unknown, active_pending_ops,
    unresolved_legacy_journals, pending_index_raw,
):
    try:
        legacy_routes = _owner.op_scope.legacy_recovery_routes(root_path)
        for lr in legacy_routes:
            unresolved_legacy_journals.append(lr)
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.PENDING,
                _owner.codec.Stage.BUNDLE,
                str(lr.get("run_id")),
                "zero unresolved legacy Capability/MVG apply journals",
                lr,
                lr.get("resume_ref"),
            ))
    except _owner.codec.CodecError as exc:
        pending_state_unknown = True
        diagnostics.append(exc.diagnostic.to_dict())
    except (OSError, ValueError) as exc:
        pending_state_unknown = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.BUNDLE,
            "legacy_recovery_routes",
            "readable legacy apply journals",
            str(exc)[:200],
            _owner.op_scope.CAP_PENDING,
        ))

    active_op_state_digest = _owner.codec.canonical_digest({
        "pending_index_raw_digest": _owner.codec.raw_digest(pending_index_raw) if pending_index_raw is not None else None,
        "pending_state_unknown": bool(pending_state_unknown),
        "active_pending_ops": active_pending_ops,
        "unresolved_legacy_journals": unresolved_legacy_journals,
    })
    return pending_state_unknown, active_op_state_digest
