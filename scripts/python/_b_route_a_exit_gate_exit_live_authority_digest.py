"""Exit live authority digest."""

from __future__ import annotations

from typing import Any


def _seal_and_reconsume_exit_authority(
    _owner, diagnostics, prior_err, pol_dg, cat_dg, orig_dg, triplet_raw_digests,
    triplet_projection_digest, committed_pub_digests, closure_proof_digests, active_op_state_digest,
    frozen_inv, source_ref_digests, recovery_digests, prior_doc, prior_ref,
):
    authority_digest_map: dict[str, _owner.Any] = {
        "policy_raw_digest": pol_dg,
        "catalog_raw_digest": cat_dg,
        "origins_raw_digest": orig_dg,
        "triplet_raw_digests": triplet_raw_digests,
        "triplet_definition_projection_digest": triplet_projection_digest,
        "frozen_a_refs_digests": frozen_inv["ref_digests"],
        "committed_publication_digests": committed_pub_digests,
        "exit_closure_proof_digests": closure_proof_digests,
        "active_operation_state_digest": active_op_state_digest,
        "recovery_and_source_refs_digest": _owner.codec.canonical_digest({
            "recovery_digests": recovery_digests,
            "source_ref_digests": {k: source_ref_digests[k] for k in sorted(source_ref_digests)},
        }),
    }
    authority_digest = _owner.codec.canonical_digest(authority_digest_map)

    # 9. Early AC-4 drift check on prior_eligibility before spending time on consumer alignment probes.
    reconsume_state: dict[str, _owner.Any] = {
        "requested": prior_doc is not None or prior_err is not None,
        "prior_ref": prior_ref,
        "prior_authority_digest": prior_doc.get("authority_digest") if prior_doc is not None else None,
        "live_authority_digest": authority_digest,
        "verdict": "not_requested",
        "drifted_fields": [],
    }
    reconsume_stale = False
    if prior_err is not None:
        reconsume_state["verdict"] = "invalid_prior"
        reconsume_stale = True
    elif prior_doc is not None:
        prior_map = prior_doc["authority_digest_map"]
        drifted_fields = sorted(
            k for k in set(prior_map) | set(authority_digest_map)
            if prior_map.get(k) != authority_digest_map.get(k)
        )
        reconsume_state["drifted_fields"] = drifted_fields
        if prior_doc["authority_digest"] != authority_digest or drifted_fields:
            reconsume_stale = True
            reconsume_state["verdict"] = "stale"
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.INPUT_STALE,
                _owner.codec.Stage.BUNDLE,
                "prior_a_exit_eligibility",
                prior_doc["authority_digest"],
                {"live_authority_digest": authority_digest, "drifted_fields": drifted_fields},
                prior_ref,
            ))
    return authority_digest_map, authority_digest, reconsume_state, reconsume_stale
