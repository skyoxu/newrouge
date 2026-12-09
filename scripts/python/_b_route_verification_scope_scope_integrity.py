"""Verification scope scope integrity."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _seal(_owner, scope: dict[str, Any]) -> None:
    scope["scope_id"] = _owner.codec.canonical_digest(_owner._scope_body(scope))


def _resolve_impact(_owner, root_path: Path, *, change_roots: Any, impact_proof: Any, impact_manifest_paths: list[str]) -> dict[str, Any]:
    if (change_roots is None or change_roots == []) == (impact_proof is None):
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "exactly one of change_roots or impact_proof",
                   {"change_roots": change_roots, "impact_proof": impact_proof is not None})
    if impact_proof is not None:
        result = _owner.closure.revalidate_impact_proof(root_path, impact_proof, manifest_paths=impact_manifest_paths,
                                                 operation="verification_scope_impact")
        if not result.get("ok"):
            diag = (result.get("diagnostics") or [{}])[0]
            code = diag.get("reason_code") if type(diag) is dict else None
            try:
                reason = _owner.codec.ReasonCode(code)
            except ValueError:
                reason = _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED
            raise _owner._err(reason, "valid sealed Story 4.1 impact proof", diag, stage=_owner.codec.Stage.SCHEMA)
        if result.get("status") != "valid_reused":
            raise _owner._err(_owner.codec.ReasonCode.INPUT_STALE,
                       "frozen impact proof must revalidate as valid_reused; recompute it from change_roots",
                       {"status": result.get("status"), "invalidated_partitions": result.get("invalidated_partitions")})
    else:
        result = _owner.closure.compute_impact_closure(root_path, change_roots=change_roots,
                                                manifest_paths=impact_manifest_paths,
                                                operation="verification_scope_impact")
        if not result.get("ok"):
            diag = (result.get("diagnostics") or [{}])[0]
            try:
                reason = _owner.codec.ReasonCode(diag.get("reason_code"))
            except ValueError:
                reason = _owner.codec.ReasonCode.UNRESOLVED_REFERENCE
            raise _owner._err(reason, "computable Story 4.1 impact closure", diag)
    if result.get("plan_ids_filter"):
        raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                   "impact proof must cover every committed plan; a plan filter would crop obligations",
                   result.get("plan_ids_filter"))
    return result
