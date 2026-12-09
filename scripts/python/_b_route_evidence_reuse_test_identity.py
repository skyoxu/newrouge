"""Evidence reuse test identity."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_evidence_reuse_test_identity_inputs as _test_identity_inputs


def compute_test_evidence_identity(
    _owner, execution_root: Path, *, test_spec: dict[str, Any], snapshot_digest: str,
    source_revision: str, workspace_dirty: bool, toolchain_env: dict[str, Any] | None,
    verification_semantics: dict[str, Any] | None,
) -> dict[str, Any]:
    """Compute canonical identity for a test execution bound to exact snapshot, inputs, semantics, and toolchain."""
    exec_root = Path(execution_root).resolve()
    _owner.inventory.no_reparse(exec_root)

    test_id = str(test_spec.get("id") or test_spec.get("test_id") or "")
    kind = str(test_spec.get("kind") or "")
    test_path = str(test_spec.get("path") or "").replace("\\", "/")
    while test_path.startswith("./"):
        test_path = test_path.removeprefix("./")
    selector = test_spec.get("selector")
    selector_str = str(selector) if selector is not None else ""
    min_tests = int(test_spec.get("min_tests") or 1)
    manifest_evidence_level = str(test_spec.get("manifest_evidence_level") or test_spec.get("evidence_level") or "")
    evidence_level = _owner._normalize_evidence_level(kind, test_spec.get("evidence_level") or manifest_evidence_level)

    file_hashes = _test_identity_inputs._read_relevant_test_file_hashes(_owner, exec_root, test_spec, test_path, kind)

    relevant_input_digest = _owner.codec.canonical_digest(file_hashes)

    sem = dict(verification_semantics or {})
    normalized_semantics = {
        "challenge": str(sem.get("challenge") or test_spec.get("challenge") or ""),
        "challenge_input": bool(sem.get("challenge_input", False)),
        "input_authenticity_required": bool(sem.get("input_authenticity_required", evidence_level == "engine-input")),
        "input_authenticity_valid": bool(sem.get("input_authenticity_valid", True)),
        "evidence_authenticity": str(sem.get("evidence_authenticity") or "protocol_fixture"),
        "protocol_fixture_only": bool(sem.get("protocol_fixture_only", True)),
    }

    env = dict(toolchain_env or {})
    normalized_toolchain = {
        "os_platform": str(env.get("os_platform") or ""),
        "dotnet_version": str(env.get("dotnet_version") or "unavailable"),
        "dotnet_genuine": bool(env.get("dotnet_genuine", False)),
        "godot_version": str(env.get("godot_version") or "unavailable"),
        "godot_genuine": bool(env.get("godot_genuine", False)),
        "godot_bin_kind": str(env.get("godot_bin_kind") or "unavailable"),
    }

    identity_payload = {
        "test_id": test_id,
        "kind": kind,
        "path": test_path,
        "selector": selector_str,
        "min_tests": min_tests,
        "evidence_level": evidence_level,
        "manifest_evidence_level": manifest_evidence_level,
        "snapshot_digest": str(snapshot_digest or ""),
        "source_revision": str(source_revision or ""),
        "workspace_dirty": bool(workspace_dirty),
        "test_relevant_input_digest": relevant_input_digest,
        "verification_semantics": normalized_semantics,
        "toolchain_identity": normalized_toolchain,
    }
    evidence_identity_id = _owner.codec.canonical_digest(identity_payload)
    return {
        "evidence_identity_id": evidence_identity_id,
        "test_id": test_id,
        "kind": kind,
        "path": test_path,
        "selector": selector_str,
        "min_tests": min_tests,
        "evidence_level": evidence_level,
        "manifest_evidence_level": manifest_evidence_level,
        "snapshot_digest": str(snapshot_digest or ""),
        "source_revision": str(source_revision or ""),
        "workspace_dirty": bool(workspace_dirty),
        "test_relevant_input_digest": relevant_input_digest,
        "relevant_input_files": sorted(file_hashes.keys()),
        "relevant_input_hashes": file_hashes,
        "verification_semantics": normalized_semantics,
        "toolchain_identity": normalized_toolchain,
        "identity_payload": identity_payload,
    }
