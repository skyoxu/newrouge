"""Verification scope revalidation replacement."""

from __future__ import annotations


def _rebuild_prior_verification_scope(_owner, root_path, old, operation):
    request = old["request"]
    replacement = None
    replacement_diag = None
    try:
        replacement = _owner._build_scope(
            root_path, change_roots=request["change_roots"], impact_proof=None,
            impact_manifest_paths=list(request["impact_manifest_paths"]), tasks=list(request["in_scope_task_ids"]),
            plans=list(request["in_scope_plan_ids"]), flows=list(request["in_scope_flow_ids"]),
            manifests=list(request["manifest_paths"]), cumulative=list(request["cumulative_baseline_manifests"]),
            delta=_owner._load_delta(root_path, request["scope_delta"])[0] if request["scope_delta"] is not None else None,
            operation=operation)
    except _owner.codec.CodecError as err:
        replacement_diag = err.diagnostic.to_dict()
    return replacement, replacement_diag
