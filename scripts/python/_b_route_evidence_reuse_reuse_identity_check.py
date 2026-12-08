"""Evidence reuse reuse identity check."""

from __future__ import annotations


def _matches_prior_test_identity(
    _owner, matched_entry, cdoc, prior_receipt, cand_label, test_id, kind, current_identity,
    cur_sem, expected_selector, min_tests, _reject,
):
    prior_tid = matched_entry.get("test_identity") if isinstance(matched_entry.get("test_identity"), dict) else None
    if prior_tid is not None:
        field_diffs: list[str] = []
        for key in ("kind", "path", "selector", "min_tests", "evidence_level", "test_relevant_input_digest"):
            if prior_tid.get(key) != current_identity.get(key):
                field_diffs.append(key)
        if field_diffs:
            _reject(
                cand_label,
                "test_identity_mismatch",
                f"Prior test {test_id} differs on identity fields: {field_diffs}",
            )
            return False
        prior_sem = prior_tid.get("verification_semantics") or {}
        if prior_sem != cur_sem:
            _reject(
                cand_label,
                "verification_semantics_mismatch",
                f"Verification semantics differ (prior={prior_sem.get('evidence_authenticity')}, current={cur_sem.get('evidence_authenticity')})",
            )
            return False
        prior_tc = prior_tid.get("toolchain_identity") or {}
        if prior_tc != current_identity.get("toolchain_identity"):
            _reject(cand_label, "toolchain_identity_mismatch", "Toolchain versions/platform differ from prior run")
            return False
        if prior_tid.get("evidence_identity_id") != current_identity.get("evidence_identity_id"):
            _reject(cand_label, "evidence_identity_mismatch", "Canonical evidence_identity_id does not match")
            return False
    else:
        # Fallback check for Story 4.3 sealed coverage-receipt.json that did not embed test_identity.
        if str(matched_entry.get("kind") or "") != kind:
            _reject(cand_label, "test_identity_mismatch", "Test kind differs from prior run")
            return False
        prior_ev_level = _owner._normalize_evidence_level(kind, matched_entry.get("evidence_level"))
        if prior_ev_level != current_identity["evidence_level"]:
            _reject(cand_label, "test_identity_mismatch", "Test evidence_level differs from prior run")
            return False
        prior_env = prior_receipt.get("environment") or {}
        prior_fixture = bool(prior_env.get("protocol_fixture_only", True))
        if prior_fixture != bool(cur_sem.get("protocol_fixture_only", True)):
            _reject(cand_label, "evidence_authenticity_mismatch", "Protocol fixture evidence cannot satisfy real runtime run")
            return False
        prior_auth = str(matched_entry.get("evidence_authenticity") or prior_env.get("evidence_authenticity") or "protocol_fixture")
        if prior_auth != str(cur_sem.get("evidence_authenticity") or "protocol_fixture"):
            _reject(cand_label, "evidence_authenticity_mismatch", "Evidence authenticity differs from prior run")
            return False
        cur_tc = current_identity["toolchain_identity"]
        if (
            str(prior_env.get("dotnet_version") or "unavailable") != cur_tc["dotnet_version"]
            or str(prior_env.get("godot_version") or "unavailable") != cur_tc["godot_version"]
            or str(prior_env.get("os_platform") or "") != cur_tc["os_platform"]
        ):
            _reject(cand_label, "toolchain_identity_mismatch", "Prior toolchain environment differs from current run")
            return False
        if str(cdoc.get("expected") or "") != expected_selector or int(cdoc.get("min_tests") or 0) != min_tests:
            _reject(cand_label, "test_identity_mismatch", "Prior command_record expected selector or min_tests differs")
            return False
    return True
