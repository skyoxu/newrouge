"""Evidence reuse build identity."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_evidence_reuse_build_artifact_sources as _build_artifact_sources


def compute_build_artifact_identity(
    _owner, execution_root: Path, *, kind: str, toolchain_env: dict[str, Any] | None,
    configuration: str,
) -> dict[str, Any]:
    """Compute canonical identity for a dotnet_build or godot_prewarm artifact."""
    if kind not in {"dotnet_build", "godot_prewarm"}:
        raise ValueError(f"Unsupported build artifact kind: {kind}")
    exec_root = Path(execution_root).resolve()
    _owner.inventory.no_reparse(exec_root)
    env = dict(toolchain_env or {})
    source_files: dict[str, str] = {}

    if kind == "dotnet_build":
        source_digest, toolchain, artifact_files, has_compiled_output = _build_artifact_sources._collect_dotnet_build_identity(_owner,
            exec_root, env, configuration, source_files,
        )
    else:
        source_digest, toolchain, artifact_files, has_compiled_output = _build_artifact_sources._collect_godot_build_identity(_owner, exec_root, env, source_files)

    artifact_present = bool(has_compiled_output)
    artifact_digest = _owner.codec.canonical_digest(artifact_files) if artifact_files else None
    identity_payload = {
        "kind": kind,
        "configuration": str(configuration),
        "source_digest": source_digest,
        "toolchain": toolchain,
    }
    build_artifact_id = _owner.codec.canonical_digest(identity_payload)
    return {
        "kind": kind,
        "configuration": str(configuration),
        "build_artifact_id": build_artifact_id,
        "source_digest": source_digest,
        "source_file_count": len(source_files),
        "toolchain": toolchain,
        "artifact_present": artifact_present,
        "artifact_digest": artifact_digest,
        "artifact_files": artifact_files,
        "identity_payload": identity_payload,
    }
