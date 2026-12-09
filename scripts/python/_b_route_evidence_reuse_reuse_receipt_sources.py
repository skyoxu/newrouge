"""Evidence reuse reuse receipt sources."""

from __future__ import annotations

from typing import Any


def _resolve_test_reuse_candidate(_owner, root, raw_cand, cand_label, _reject):
    try:
        cand_path, _cand_rel = _owner._normalize_repo_rel(root, raw_cand, allow_logs=True)
    except ValueError as exc:
        _reject(cand_label, "unsafe_path", str(exc))
        return None

    if not cand_path.exists():
        _reject(cand_label, "candidate_not_found", f"Prior evidence source not found: {cand_label}")
        return None

    prior_run_dir = cand_path
    explicit_file_doc: dict[str, Any] | None = None
    if cand_path.is_file():
        try:
            explicit_file_doc = _owner.codec.strict_json_loads(cand_path.read_bytes())
        except (OSError, ValueError, _owner.codec.CodecError) as exc:
            _reject(cand_label, "corrupt_prior_receipt", f"Corrupt JSON file: {exc}")
            return None
        if _owner.is_planning_adoption_payload(explicit_file_doc):
            _reject(
                cand_label,
                "planning_adoption_not_runtime_evidence",
                "Story 2.9 planning capability adoption receipt cannot be used as runtime test evidence",
            )
            return None
        schema = explicit_file_doc.get("schema_version") if isinstance(explicit_file_doc, dict) else None
        if schema not in {_owner.EXECUTION_RECEIPT_SCHEMA, _owner.MVG_SUMMARY_SCHEMA}:
            _reject(cand_label, "unknown_schema", f"Unsupported prior evidence schema: {schema}")
            return None
        prior_run_dir = cand_path.parent
    elif cand_path.is_dir():
        # Reject a directory missing sealed coverage-receipt.json (including Story 2.9 adoption-only dirs).
        if not (cand_path / "coverage-receipt.json").is_file():
            found_adoption = False
            for probe_name in ("adoption.json", "receipt.json", "capability-adoption.json"):
                probe = cand_path / probe_name
                if probe.is_file() and not probe.is_symlink():
                    try:
                        pdoc = _owner.codec.strict_json_loads(probe.read_bytes())
                        if _owner.is_planning_adoption_payload(pdoc):
                            found_adoption = True
                            break
                    except (OSError, ValueError, _owner.codec.CodecError):
                        pass
            if found_adoption:
                _reject(
                    cand_label,
                    "planning_adoption_not_runtime_evidence",
                    "Directory contains planning adoption receipt, not runtime MVG execution evidence",
                )
                return None
            _reject(cand_label, "missing_prior_run_receipt", "Prior run directory missing sealed coverage-receipt.json")
            return None
    else:
        _reject(cand_label, "invalid_candidate", "Candidate must be a run directory or receipt JSON file")
        return None
    return prior_run_dir


def _read_sealed_test_reuse_inputs(_owner, prior_run_dir, cand_label, _reject):
    manifest_file = prior_run_dir / "input-manifest.json"
    if not manifest_file.is_file() or manifest_file.is_symlink():
        _reject(cand_label, "corrupt_or_missing_input_manifest", "Missing input-manifest.json in prior run directory")
        return None
    try:
        _owner.inventory.no_reparse(manifest_file)
        input_manifest = _owner.codec.strict_json_loads(manifest_file.read_bytes())
    except (OSError, ValueError, _owner.codec.CodecError) as exc:
        _reject(cand_label, "corrupt_or_missing_input_manifest", f"Corrupt input-manifest.json: {exc}")
        return None
    if (
        not isinstance(input_manifest, dict)
        or not isinstance(input_manifest.get("files"), dict)
        or not isinstance(input_manifest.get("snapshot_digest"), str)
    ):
        _reject(cand_label, "corrupt_or_missing_input_manifest", "Invalid input-manifest.json structure")
        return None
    recomputed_snap = _owner.compute_snapshot_digest(input_manifest["files"])
    if recomputed_snap != input_manifest["snapshot_digest"]:
        _reject(cand_label, "corrupt_or_missing_input_manifest", "input-manifest.json snapshot_digest does not match files map")
        return None

    # 2. Require a valid sealed coverage-receipt.json (no unsealed summary.json-only fallback!).
    receipt_file = prior_run_dir / "coverage-receipt.json"
    if not receipt_file.is_file() or receipt_file.is_symlink():
        _reject(cand_label, "missing_prior_run_receipt", "Missing sealed coverage-receipt.json in prior run directory")
        return None
    try:
        _owner.inventory.no_reparse(receipt_file)
        prior_receipt = _owner.codec.strict_json_loads(receipt_file.read_bytes())
    except (OSError, ValueError, _owner.codec.CodecError) as exc:
        _reject(cand_label, "corrupt_coverage_receipt", f"Corrupt coverage-receipt.json: {exc}")
        return None
    if _owner.is_planning_adoption_payload(prior_receipt):
        _reject(cand_label, "planning_adoption_not_runtime_evidence", "coverage-receipt.json is a planning adoption payload")
        return None
    if not _owner.verify_receipt_seal(prior_receipt):
        _reject(cand_label, "corrupt_coverage_receipt", "coverage-receipt.json failed receipt_id integrity seal")
        return None
    return (input_manifest, prior_receipt)
