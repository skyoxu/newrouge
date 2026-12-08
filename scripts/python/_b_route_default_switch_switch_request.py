"""Switch request."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build_switch_request(_owner, root: Path | str, *, operation_id: str, action: str, candidate_policy: dict[str, Any] | None, rehearsal_receipt_ref: str | None, rehearsal_receipt_digest: str | None, compensates: dict[str, Any] | None, consumer_alignment_ok: bool, e2e_recovery_ready: bool) -> dict[str, Any]:
    """Build a schema-valid policy-switch or policy-compensation request bound to exact live before digests."""
    root_path = _owner.Path(root).resolve()
    pol_raw, pol_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
    orig_raw, _ = _owner._read_json(root_path, _owner.ORIGINS_PATH)
    cat_raw, _ = _owner._read_json(root_path, _owner.CATALOG_PATH)
    ev_raw = _owner._read_bytes(root_path, _owner.REWARD_DUAL_PATH_EVIDENCE_PATH)
    assert pol_raw is not None and orig_raw is not None and cat_raw is not None and ev_raw is not None

    if candidate_policy is None:
        target_route = "B" if action == "switch_default_to_b" else "A"
        candidate_policy = _owner.build_candidate_policy(
            root_path,
            current_policy_doc=pol_doc,
            target_default_route=target_route,
            a_write_allowed=True,
        )

    request: dict[str, _owner.Any] = {
        "schema_version": _owner.REQUEST_SCHEMA,
        "producer": _owner.PRODUCER,
        "operation_id": operation_id,
        "action": action,
        "target_scope": _owner.TARGET_SCOPE,
        "contract_version": _owner.CONTRACT_VERSION,
        "candidate_policy": _owner.deepcopy(candidate_policy),
        "candidate_policy_digest": _owner.codec.canonical_digest(candidate_policy),
        "expected_before": {
            "policy_raw_digest": _owner.codec.raw_digest(pol_raw),
            "origins_raw_digest": _owner.codec.raw_digest(orig_raw),
            "catalog_raw_digest": _owner.codec.raw_digest(cat_raw),
        },
        "prerequisites": {
            "consumer_alignment_ok": bool(consumer_alignment_ok),
            "e2e_recovery_ready": bool(e2e_recovery_ready),
            "reward_dual_path_evidence_path": _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
            "reward_dual_path_evidence_digest": _owner.codec.raw_digest(ev_raw),
            "rehearsal_receipt_ref": rehearsal_receipt_ref,
            "rehearsal_receipt_digest": rehearsal_receipt_digest,
        },
        "compensates": _owner.deepcopy(compensates),
    }
    _owner.journal.validate_operation_request(request)
    return request
