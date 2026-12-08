"""Scope runner run snapshot."""

from __future__ import annotations


def _prepare_scoped_snapshot(_owner, state) -> bool:
    state.execution_root = state.root
    if state.mode == "run" or state.snapshot_mode == "commit":
        state.execution_root = state.out / "snapshot"
        snap = _owner.prepare_snapshot(
            state.root,
            state.execution_root,
            state.revision,
            "main" if state.snapshot_mode == "commit" else "workspace",
            state.deadline,
        )
        state.receipt["source_revision"] = snap["source_revision"]
        state.receipt["snapshot_digest"] = snap["snapshot_digest"]
        state.summary["input_manifest"] = str(state.out / "input-manifest.json")
        _owner._stage_sealed_b_route_log_refs(state.root, state.execution_root)
    else:
        state.receipt["source_revision"] = state.revision

    snap_manifest_path = _owner.safe_path(state.execution_root, state.manifest_rel)
    if not snap_manifest_path.is_file():
        state.receipt["reason_code"] = "file_not_found"
        state.receipt["reason"] = f"Manifest missing from isolated snapshot: {state.manifest_rel}"
        return False
    snap_manifest_sha = _owner.manifest_sha256(snap_manifest_path.read_bytes())
    if snap_manifest_sha != state.expected_manifest_sha:
        state.receipt["reason_code"] = "input_stale" if state.snapshot_mode == "commit" else "digest_mismatch"
        state.receipt["reason"] = (
            f"Snapshot manifest SHA256 mismatch: expected {state.expected_manifest_sha}, got {snap_manifest_sha}"
        )
        state.receipt["drift"]["pre_run_valid"] = False
        state.receipt["drift"]["drift_detected"] = True
        return False
    return True


def _recheck_prepared_snapshot_scope(_owner, state) -> bool:
    if state.execution_root != state.root:
        snap_reval = _owner.verification_scope.revalidate_verification_scope(state.execution_root, state.scope_doc)
        if not snap_reval.get("ok") or not snap_reval.get("valid") or snap_reval.get("stale"):
            state.receipt["drift"] = {
                "pre_run_valid": False,
                "post_run_valid": False,
                "drift_detected": True,
                "invalidated_obligations": list(snap_reval.get("invalidated_obligations") or []),
                "invalidated_flows": list(snap_reval.get("invalidated_flows") or []),
                "replacement_scope_id": snap_reval.get("replacement_scope_id"),
            }
            state.receipt["status"] = "blocked"
            state.receipt["reason_code"] = "input_stale"
            state.receipt["reason"] = (
                "VerificationScope does not match prepared execution snapshot "
                "(snapshot inputs differ from scope_id); rebuild scope for target revision"
            )
            state.receipt["diagnostics"].extend(list(snap_reval.get("diagnostics") or []))
            return False
    return True


def _recheck_live_scope_under_lease(_owner, state) -> bool:
    pre_reval = _owner.verification_scope.revalidate_verification_scope(state.root, state.scope_doc)
    live_sha_under_lease = (
        _owner.manifest_sha256(state.live_manifest_path.read_bytes()) if state.live_manifest_path.is_file() else ""
    )
    if (
        not pre_reval.get("ok")
        or not pre_reval.get("valid")
        or pre_reval.get("stale")
        or live_sha_under_lease != state.expected_manifest_sha
    ):
        state.receipt["drift"] = {
            "pre_run_valid": False,
            "post_run_valid": False,
            "drift_detected": True,
            "invalidated_obligations": list(pre_reval.get("invalidated_obligations") or []),
            "invalidated_flows": list(pre_reval.get("invalidated_flows") or []),
            "replacement_scope_id": pre_reval.get("replacement_scope_id"),
        }
        state.receipt["reason_code"] = "input_stale"
        state.receipt["reason"] = "VerificationScope drifted before execution; rebuild scope before running"
        state.receipt["diagnostics"].extend(list(pre_reval.get("diagnostics") or []))
        return False
    state.receipt["drift"]["pre_run_valid"] = True
    return True


def _validate_live_manifest_authority(_owner, state) -> bool:
    try:
        state.live_manifest_path, state.manifest_rel = _owner._normalize_repo_rel(state.root, state.manifest_arg, allow_logs=False)
    except ValueError as exc:
        state.receipt["reason_code"] = "unsafe_path"
        state.receipt["reason"] = str(exc)
        return False
    state.receipt["manifest"] = state.manifest_rel

    state.allowed_manifests = _owner._scope_manifest_map(state.scope_doc)
    if state.manifest_rel not in state.allowed_manifests:
        state.receipt["reason_code"] = "manifest_mismatch"
        state.receipt["reason"] = (
            f"Manifest {state.manifest_rel} is not declared in VerificationScope authority_refs "
            f"({sorted(state.allowed_manifests)})"
        )
        state.receipt["diagnostics"].append({
            "reason_code": "manifest_mismatch",
            "expected": sorted(state.allowed_manifests),
            "actual": state.manifest_rel,
        })
        return False

    if not state.live_manifest_path.is_file():
        state.receipt["reason_code"] = "file_not_found"
        state.receipt["reason"] = f"Manifest file not found: {state.manifest_rel}"
        return False

    live_manifest_sha = _owner.manifest_sha256(state.live_manifest_path.read_bytes())
    state.expected_manifest_sha = state.allowed_manifests[state.manifest_rel]
    state.receipt["manifest_sha256"] = live_manifest_sha
    if live_manifest_sha != state.expected_manifest_sha:
        state.receipt["reason_code"] = "digest_mismatch"
        state.receipt["reason"] = (
            f"Manifest SHA256 mismatch for {state.manifest_rel}: expected {state.expected_manifest_sha}, got {live_manifest_sha}"
        )
        return False

    state.live_manifest_doc = _owner.read_manifest(state.root, state.manifest_rel)
    return True


def _validate_isolated_manifest(_owner, state) -> bool:
    state.manifest_doc = _owner.read_manifest(state.execution_root, state.manifest_rel)
    state.summary.update(
        mvg_id=state.manifest_doc.get("mvg_id"),
        baseline_lineage=state.manifest_doc.get("baseline_lineage"),
        coverage=state.manifest_doc.get("coverage", {}),
    )
    val_errors, val_code = _owner._validate_manifest_for_scope(
        state.execution_root, state.manifest_doc, state.scope_doc, state.manifest_rel, is_superset=state.is_superset
    )
    state.summary["validation_errors"] = val_errors
    if val_errors:
        state.receipt["reason_code"] = val_code
        state.receipt["reason"] = "; ".join(val_errors)
        state.receipt["diagnostics"].append({"reason_code": val_code, "errors": val_errors})
        return False
    return True


def _verify_scope_after_dispatch(_owner, state) -> bool:
    post_reval = _owner.verification_scope.revalidate_verification_scope(state.root, state.scope_doc)
    live_sha_after = (
        _owner.manifest_sha256(state.live_manifest_path.read_bytes())
        if state.live_manifest_path.is_file() else ""
    )
    drifted = (
        not post_reval.get("ok")
        or not post_reval.get("valid")
        or bool(post_reval.get("stale"))
        or live_sha_after != state.expected_manifest_sha
    )
    state.receipt["drift"] = {
        "pre_run_valid": True,
        "post_run_valid": not drifted,
        "drift_detected": drifted,
        "invalidated_obligations": list(post_reval.get("invalidated_obligations") or []),
        "invalidated_flows": list(post_reval.get("invalidated_flows") or []),
        "replacement_scope_id": post_reval.get("replacement_scope_id"),
    }
    if drifted:
        state.receipt["status"] = "blocked"
        state.receipt["reason_code"] = "input_stale"
        state.receipt["reason"] = "Inputs/bindings/manifest drifted during execution; observed steps preserved"
        state.receipt["automated_scope_passed"] = False
        state.receipt["runtime_verified"] = False
        state.exit_code = 1
        return False
    return True
