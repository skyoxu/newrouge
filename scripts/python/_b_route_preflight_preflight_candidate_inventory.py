"""Preflight candidate inventory."""

from __future__ import annotations

def _candidate_inventory(_owner, observations, epics, candidate, current_inventory, *, zero_task_manifest_absence):
    """Use native owners on the candidate after-image without a shadow tree."""
    view = _owner.CandidateView(observations, candidate)
    native = _owner.inventory.Snapshot(observations.root, epics, read_bytes=view.read, virtual_files=candidate)
    header = native._canonical_inputs()
    tasks = native.tasks()
    source_set = native.source_set()
    manifest_paths = sorted({source for role, source in current_inventory["discovery"] if role == "manifest"}
        | {source for source in candidate if source.startswith("docs/testing/mvg/")})
    manifests = native.manifests(manifest_paths)
    current = {"inputs": [native.inputs[key] for key in sorted(native.inputs)],
        "canonical_inputs": header.get("inputDocuments"), "tasks": tasks, "source_set": source_set,
        "manifests": manifests, "task_and_manifest_references": native.references,
        "diagnostics": native.diagnostics}
    lawful_absence = zero_task_manifest_absence and not manifest_paths and not _owner.protection._join(tasks["documents"])[0]
    diagnostics = _owner._native_diagnostics(current, epics, lawful_absence=lawful_absence, view="candidate")
    closure = {"inputs": [{"path": row["path"], "exists": row["exists"], "raw_digest": row["raw_sha256"]}
                          for row in current["inputs"]],
        "source_set": source_set, "manifest_paths": manifest_paths, "references": native.references}
    return {**closure, "content_identity": _owner.codec.canonical_digest(closure),
        "owning_diagnostics": native.diagnostics,
        "claim": "candidate_native_static_validation_only", "runtime_verified": False}, diagnostics
