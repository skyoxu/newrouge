"""Completion verdict verdict receipt inputs."""

from __future__ import annotations

from typing import Any


def _pin_completion_receipts_to_snapshot(
    _owner, root_path, norm_receipts, scope_doc, manifest_tests, manifest_doc, manifest_rel,
    manifest_sha, payload,
):
    loaded_receipts: list[dict[str, Any]] = []
    for r_arg in norm_receipts:
        loaded_receipts.append(
            _owner._load_and_verify_receipt(
                root_path,
                r_arg,
                scope=scope_doc,
                manifest_tests=manifest_tests,
            )
        )
    payload["receipt_paths"] = [r["path"] for r in loaded_receipts]

    # Enforce zero cross-snapshot splicing across all receipts
    snap_digest, src_rev, ws_dirty = _owner._check_cross_snapshot_consistency(loaded_receipts)
    payload["snapshot_digest"] = snap_digest
    payload["source_revision"] = src_rev
    payload["workspace_dirty"] = ws_dirty

    # Check receipt manifest consistency when both manifest and receipts provided
    if manifest_doc is not None and manifest_sha is not None:
        for r in loaded_receipts:
            rdoc = r["doc"]
            r_msha = rdoc.get("manifest_sha256")
            if rdoc.get("manifest") == manifest_rel:
                if not isinstance(r_msha, str) or not r_msha.strip():
                    raise _owner._err(
                        _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                        _owner.codec.Stage.CONTENT,
                        r["path"],
                        manifest_sha,
                        r_msha,
                        r["path"],
                    )
                if r_msha != manifest_sha:
                    raise _owner._err(
                        _owner.codec.ReasonCode.DIGEST_MISMATCH,
                        _owner.codec.Stage.CONTENT,
                        r["path"],
                        manifest_sha,
                        r_msha,
                        r["path"],
                    )
    return loaded_receipts, snap_digest


def _summarize_completion_runtime_evidence(_owner, root_path, loaded_receipts, scope_doc, norm_manual_arg, snap_digest, payload):
    passed_tests, failed_tests, skipped_tests, not_run_blocking = _owner._merge_receipt_tests(loaded_receipts)
    payload["failed_tests"] = failed_tests
    payload["skipped_tests"] = skipped_tests
    any_protocol_fixture = any(r["protocol_fixture_only"] for r in loaded_receipts)
    all_receipts_automated_scope_passed = bool(loaded_receipts) and all(r["automated_scope_passed"] for r in loaded_receipts)
    all_receipts_runtime_verified = bool(loaded_receipts) and all(r["runtime_verified"] for r in loaded_receipts)

    # Load & verify manual signoff if provided
    manual_verified_map, _ = _owner._load_and_verify_manual_signoff(
        root_path,
        norm_manual_arg,
        expected_scope_id=scope_doc.get("scope_id") if scope_doc else None,
        expected_snapshot_digest=snap_digest,
    )
    payload["manual_signoff_verified"] = sorted(manual_verified_map.keys())
    return (passed_tests, failed_tests, skipped_tests, not_run_blocking, any_protocol_fixture,
            all_receipts_automated_scope_passed, all_receipts_runtime_verified, manual_verified_map)
