"""Exit closure proofs."""

from __future__ import annotations

from _b_route_a_exit_gate_exit_closure_authority_file import _decode_exit_closure_file
from _b_route_a_exit_gate_exit_closure_authority_file import _read_declared_exit_closure_file
from _b_route_a_exit_gate_exit_closure_authority_file import _read_exit_closure_items
from _b_route_a_exit_gate_exit_closure_proof_validation import _index_exit_closure_items
from pathlib import Path
from typing import Any


def _load_exit_closure_proofs(_owner, root: Path, policy_doc: dict[str, Any], policy_live_digest: str | None, catalog_receipts_by_op: dict[str, dict[str, Any]], diagnostics: list[dict[str, Any]]) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]], bool]:
    """Load and verify all policy.switch_boundary.authority_refs and receipt-sealed A-exit closure proofs."""
    proofs_by_task: dict[int, dict[str, _owner.Any]] = {}
    proof_digests: list[dict[str, _owner.Any]] = []
    any_corrupt = False

    sb = policy_doc.get("switch_boundary") if isinstance(policy_doc, dict) else None
    auth_refs = sb.get("authority_refs") if isinstance(sb, dict) else None
    if not isinstance(auth_refs, list):
        any_corrupt = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.SCHEMA,
            "policy.switch_boundary.authority_refs",
            "list of OwnedRef entries",
            type(auth_refs).__name__,
            _owner.POLICY_PATH,
        ))
        return proofs_by_task, proof_digests, any_corrupt

    for ref in auth_refs:
        if not isinstance(ref, dict) or not isinstance(ref.get("files"), list) or not ref["files"]:
            any_corrupt = True
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.INVALID_REFERENCE,
                _owner.codec.Stage.REFERENCE,
                "policy.switch_boundary.authority_refs",
                "OwnedRef with nonempty files list",
                ref,
                _owner.POLICY_PATH,
            ))
            continue
        owner_kind = ref.get("owner")
        for fentry in ref["files"]:
            section_continues, any_corrupt, fpath, raw, live_dg = _read_declared_exit_closure_file(
                _owner, proof_digests, any_corrupt, diagnostics, fentry, root,
            )
            if section_continues:
                continue

            # Known non-closure authority refs still undergo full raw-digest verification above.
            section_continues, any_corrupt, doc = _decode_exit_closure_file(
                _owner, any_corrupt, diagnostics, owner_kind, fpath, raw,
            )
            if section_continues:
                continue

            section_continues, any_corrupt, closures = _read_exit_closure_items(
                _owner, any_corrupt, diagnostics, fpath, doc,
            )
            if section_continues:
                continue
            any_corrupt = _index_exit_closure_items(
                _owner, proofs_by_task, proof_digests, any_corrupt, diagnostics, fpath, live_dg, root,
                closures, catalog_receipts_by_op, policy_live_digest,
            )

    proof_digests.sort(key=lambda row: (row["path"], str(row.get("declared_raw_digest"))))
    return proofs_by_task, proof_digests, any_corrupt
