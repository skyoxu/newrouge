"""Load guarded committed and workspace topology views."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def load_topology_from_snapshot(m, snapshot: Any, task_details: list[dict[str, Any]] | None, identity_kind: str) -> dict[str, Any]:
    identity = m._identity(identity_kind, getattr(snapshot, "commit", None),
                         getattr(snapshot, "authority_ref", None))
    missing = [
        path for path in m.TOPOLOGY_ARTIFACTS.values()
        if path not in getattr(snapshot, "paths", ())
    ]
    if missing:
        return m.unavailable_topology(
            identity_kind, identity.get("revision"),
            "topology artifacts are not present in this snapshot",
            identity.get("authority_ref"),
        )
    documents: dict[str, Any] = {}
    try:
        for key, path in m.TOPOLOGY_ARTIFACTS.items():
            documents[key] = m.codec.strict_json_loads(snapshot.read_text(path))
    except (OSError, UnicodeDecodeError, m.codec.CodecError) as exc:
        result = m.unavailable_topology(
            identity_kind, identity.get("revision"),
            f"topology artifact read failed: {exc}", identity.get("authority_ref")
        )
        result["problems"] = [{"kind": "artifact_read_failed", "reason": str(exc)}]
        return result
    problems: list[dict[str, Any]] = []
    m._validate_minimum_shapes(documents, problems)
    m._validate_artifact_hashes(snapshot, documents["manifest"], problems)
    m._validate_source_hashes(
        snapshot, m._rows(documents["source_blocks"], "blocks", "source_blocks"), problems
    )
    return m.build_topology_view(
        identity, documents["manifest"], documents["source_blocks"],
        documents["requirements"], documents["capabilities"], documents["edges"],
        task_details, problems
    )


def load_workspace_topology(m, root: Path, view: str) -> dict[str, Any]:
    if view not in {"attempt", "stable", "stabilized"}:
        return m.unavailable_topology(
            "workspace", None, f"unknown workspace topology view: {view}"
        )
    if view == "stabilized":
        path = root / m.WORKSPACE_TOPOLOGY_STABILIZED
        label = "latest Chapter 5 stabilized"
    elif view == "stable":
        path = root / m.WORKSPACE_TOPOLOGY_STABLE
        label = "latest successful"
    else:
        preferred = root / m.WORKSPACE_TOPOLOGY_ATTEMPT
        path = preferred if preferred.is_file() else root / m.WORKSPACE_TOPOLOGY
        label = "last attempt"
    if not path.is_file():
        result = m.unavailable_topology(
            "workspace", None, f"no workspace/chapter-run {label} topology exists"
        )
        result["workspace_view"] = view
        return result
    try:
        payload = m.codec.strict_json_loads(path.read_text(encoding="utf-8"))
    except (OSError, m.codec.CodecError) as exc:
        result = m.unavailable_topology(
            "workspace", None, f"workspace topology preview is invalid: {exc}"
        )
        result["problems"] = [{"kind": "workspace_preview_invalid", "reason": str(exc)}]
        result["workspace_view"] = view
        return result
    identity = payload.get("identity") if isinstance(payload.get("identity"), dict) else {}
    if identity.get("kind") != "workspace":
        result = m.unavailable_topology(
            "workspace", identity.get("revision"),
            "workspace preview must declare identity.kind=workspace"
        )
        result["problems"] = [{"kind": "identity_mismatch"}]
        result["workspace_view"] = view
        return result
    revision = identity.get("revision")
    run_identity = identity.get("trigger_run_id") or identity.get("run_id")
    if not (
        isinstance(revision, str)
        and revision.startswith(("workspace:", "run:", "chapter:"))
    ) and not (isinstance(run_identity, str) and run_identity):
        result = m.unavailable_topology(
            "workspace", str(revision) if revision is not None else None,
            "workspace preview requires workspace/run identity"
        )
        result["problems"] = [{"kind": "workspace_identity_missing"}]
        result["workspace_view"] = view
        return result
    if identity.get("authority_ref") == "refs/heads/main":
        result = m.unavailable_topology(
            "workspace", str(revision) if revision is not None else None,
            "workspace preview cannot claim main authority"
        )
        result["problems"] = [{"kind": "workspace_claims_main_authority"}]
        result["workspace_view"] = view
        return result
    payload["schema_version"] = "newrouge.semantic-topology-view.v1"
    payload["available"] = bool(payload.get("available", True))
    payload["identity"] = identity
    payload["workspace_view"] = view
    # Additive provenance: a workspace view is never a main fact and never
    # advances canonical Knowledge or bypasses the trusted-ref gate.
    payload["provenance_binding"] = {
        "workspace_view": view,
        "is_main_fact": False,
        "can_advance_canonical": False,
        "trusted_ref_eligible": False,
    }
    return payload
