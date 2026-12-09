"""Evidence reuse build receipt validation."""

from __future__ import annotations


def _load_sealed_build_receipt(_owner, root, prior_ref, _reject_build):
    try:
        cand_path, _cand_rel = _owner._normalize_repo_rel(root, prior_ref, allow_logs=True)
    except ValueError as exc:
        return _reject_build("unsafe_path", str(exc))

    if not cand_path.exists():
        return _reject_build("prior_build_not_found", f"Prior build source does not exist: {prior_ref}")

    prior_run_dir = cand_path
    if cand_path.is_file():
        try:
            doc = _owner.codec.strict_json_loads(cand_path.read_bytes())
        except (OSError, ValueError, _owner.codec.CodecError) as exc:
            return _reject_build("corrupt_prior_receipt", f"Unreadable prior JSON: {exc}")
        if _owner.is_planning_adoption_payload(doc):
            return _reject_build(
                "planning_adoption_not_runtime_evidence",
                "Planning capability adoption receipt cannot supply runtime build artifacts",
            )
        if not isinstance(doc, dict) or doc.get("schema_version") not in {_owner.EXECUTION_RECEIPT_SCHEMA, _owner.MVG_SUMMARY_SCHEMA}:
            return _reject_build("unknown_schema", "Unsupported schema for --reuse-build-from")
        prior_run_dir = cand_path.parent

    receipt_path = prior_run_dir / "coverage-receipt.json"
    if not receipt_path.is_file():
        return _reject_build("missing_prior_run_receipt", f"Missing coverage-receipt.json in {prior_ref}")
    try:
        _owner.inventory.no_reparse(receipt_path)
        prior_receipt = _owner.codec.strict_json_loads(receipt_path.read_bytes())
    except (OSError, ValueError, _owner.codec.CodecError) as exc:
        return _reject_build("corrupt_coverage_receipt", f"Invalid coverage-receipt.json: {exc}")
    if _owner.is_planning_adoption_payload(prior_receipt):
        return _reject_build("planning_adoption_not_runtime_evidence", "Planning adoption payload is not a runtime receipt")
    if not _owner.verify_receipt_seal(prior_receipt):
        return _reject_build("corrupt_coverage_receipt", "Prior coverage-receipt.json failed receipt_id seal verification")
    return prior_run_dir, prior_receipt


def _validate_prior_build_identity(
    _owner, prior_run_dir, prior_receipt, kind, execution_root, toolchain_env, configuration,
    _reject_build,
):
    manifest_file = prior_run_dir / "input-manifest.json"
    if not manifest_file.is_file() or manifest_file.is_symlink():
        return _reject_build("corrupt_or_missing_input_manifest", "Prior build run missing input-manifest.json")
    try:
        _owner.inventory.no_reparse(manifest_file)
        prior_manifest = _owner.codec.strict_json_loads(manifest_file.read_bytes())
    except (OSError, ValueError, _owner.codec.CodecError) as exc:
        return _reject_build("corrupt_or_missing_input_manifest", f"Invalid prior input-manifest.json: {exc}")
    if (
        not isinstance(prior_manifest, dict)
        or not isinstance(prior_manifest.get("files"), dict)
        or not isinstance(prior_manifest.get("snapshot_digest"), str)
    ):
        return _reject_build("corrupt_or_missing_input_manifest", "Invalid prior input-manifest.json structure")
    if _owner.compute_snapshot_digest(prior_manifest["files"]) != prior_manifest["snapshot_digest"]:
        return _reject_build("corrupt_or_missing_input_manifest", "Prior input-manifest.json snapshot_digest mismatch")
    if str(prior_receipt.get("snapshot_digest") or "") != prior_manifest["snapshot_digest"]:
        return _reject_build("inconsistent_prior_snapshot_metadata", "Prior receipt snapshot_digest disagrees with input-manifest.json")
    if str(prior_receipt.get("source_revision") or "") != str(prior_manifest.get("source_revision") or ""):
        return _reject_build("inconsistent_prior_snapshot_metadata", "Prior receipt source_revision disagrees with input-manifest.json")

    pdrift = prior_receipt.get("drift") or {}
    if pdrift.get("drift_detected") or pdrift.get("post_run_valid") is False or pdrift.get("pre_run_valid") is False:
        return _reject_build("prior_run_drifted", "Prior build run experienced drift and cannot supply reusable build artifacts")
    piso = prior_receipt.get("state_isolation") or {}
    if piso.get("pollution_detected"):
        return _reject_build("prior_run_state_polluted", "Prior build run had snapshot pollution and cannot supply reusable build artifacts")

    prior_art = (prior_receipt.get("build_artifacts") or {}).get(kind)
    if not isinstance(prior_art, dict):
        return _reject_build("no_prior_build_record", f"Prior receipt has no recorded {kind} artifact")

    current_id = _owner.compute_build_artifact_identity(
        execution_root, kind=kind, toolchain_env=toolchain_env, configuration=configuration
    )
    if prior_art.get("source_digest") != current_id["source_digest"]:
        return _reject_build("build_source_digest_mismatch", f"Prior {kind} source_digest differs from current snapshot")
    if prior_art.get("build_artifact_id") != current_id["build_artifact_id"]:
        return _reject_build("build_toolchain_or_env_mismatch", f"Prior {kind} toolchain/configuration identity differs")
    if prior_art.get("status") not in {"ready", "built", "passed"}:
        return _reject_build("prior_build_not_ready", f"Prior {kind} status is not ready")
    return prior_art
