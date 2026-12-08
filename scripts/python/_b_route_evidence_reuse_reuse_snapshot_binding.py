"""Evidence reuse reuse snapshot binding."""

from __future__ import annotations

from typing import Any


def _check_test_reuse_snapshot(_owner, prior_run_dir, cand_label, input_manifest, prior_receipt, current_identity, _reject):
    prior_summary: dict[str, Any] | None = None
    summary_file = prior_run_dir / "summary.json"
    if summary_file.is_file():
        try:
            _owner.inventory.no_reparse(summary_file)
            prior_summary = _owner.codec.strict_json_loads(summary_file.read_bytes())
        except (OSError, ValueError, _owner.codec.CodecError) as exc:
            _reject(cand_label, "corrupt_summary", f"Corrupt summary.json: {exc}")
            return False, None
        if _owner.is_planning_adoption_payload(prior_summary):
            _reject(cand_label, "planning_adoption_not_runtime_evidence", "summary.json is a planning adoption payload")
            return False, None
        if not isinstance(prior_summary, dict) or prior_summary.get("schema_version") != _owner.MVG_SUMMARY_SCHEMA:
            _reject(cand_label, "unknown_schema", "Unsupported summary.json schema_version")
            return False, None

    # 3. Verify snapshot_digest, source_revision, workspace_dirty, drift, and state isolation.
    prior_snap_digest = str(prior_receipt.get("snapshot_digest") or "")
    prior_src_rev = str(prior_receipt.get("source_revision") or "")
    prior_dirty = bool(prior_receipt.get("workspace_dirty", False))

    if prior_snap_digest != input_manifest["snapshot_digest"]:
        _reject(cand_label, "inconsistent_prior_snapshot_metadata", "Receipt snapshot_digest disagrees with input-manifest.json")
        return False, None
    if prior_src_rev != str(input_manifest.get("source_revision") or ""):
        _reject(cand_label, "inconsistent_prior_snapshot_metadata", "Receipt source_revision disagrees with input-manifest.json")
        return False, None
    if prior_snap_digest != current_identity["snapshot_digest"]:
        _reject(
            cand_label,
            "snapshot_digest_mismatch",
            "Prior run snapshot_digest differs; cross-snapshot evidence splicing is forbidden",
        )
        return False, None
    if prior_src_rev != current_identity["source_revision"]:
        _reject(cand_label, "source_revision_mismatch", "Prior run source_revision differs from current snapshot")
        return False, None
    if prior_dirty != bool(current_identity["workspace_dirty"]):
        _reject(cand_label, "workspace_dirty_mismatch", "Prior run workspace_dirty flag differs from current run")
        return False, None

    pdrift = prior_receipt.get("drift") or {}
    if pdrift.get("drift_detected") or pdrift.get("post_run_valid") is False or pdrift.get("pre_run_valid") is False:
        _reject(cand_label, "prior_run_drifted", "Prior run experienced drift and cannot supply reusable evidence")
        return False, None
    piso = prior_receipt.get("state_isolation") or {}
    if piso.get("pollution_detected"):
        _reject(cand_label, "prior_run_state_polluted", "Prior run had mutable state pollution and cannot be reused")
        return False, None

    # Verify every test-relevant file hash matches prior input-manifest.json["files"].
    prior_manifest_files = input_manifest["files"]
    input_mismatch: list[str] = []
    for rel_file, cur_hash in (current_identity.get("relevant_input_hashes") or {}).items():
        prior_hash = prior_manifest_files.get(rel_file, "missing")
        if prior_hash != cur_hash:
            input_mismatch.append(rel_file)
    if input_mismatch:
        _reject(
            cand_label,
            "relevant_input_digest_mismatch",
            f"Test-relevant inputs changed since prior run: {input_mismatch[:5]}",
        )
        return False, None
    return (True, prior_summary)
