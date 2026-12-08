"""Knowledge projection provenance."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _initial_projection_provenance(_owner, mode, identity, warnings):
    return {
        "mode": mode,
        "has_git": identity["has_git"],
        "branch": identity["current_branch"],
        "head_commit": identity["head_commit"],
        "main_commit": identity["main_commit"],
        "head_matches_main": identity["head_matches_main"],
        "dirty_workspace": False,
        "dirty_tracked_sources": False,
        "dirty_tracked_paths": [],
        "dirty_untracked_paths": [],
        "authority_ref": "local-workspace",
        "snapshot_source": None,
        "snapshot_commit": None,
        "is_main_fact": False,
        "trusted_ref_eligible": False,
        "can_advance_canonical": False,
        "pointers_advanced": False,
        "workspace_view": mode if mode in _owner.WORKSPACE_TOPOLOGY_VIEWS else None,
        "workspace_topology_identity": None,
        "workspace_topology_available": None,
        "warnings": warnings,
    }


def _bind_provenance(_owner, root: Path, mode: str) -> tuple[Any, dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    identity = _owner._git_identity(root)
    warnings: list[dict[str, Any]] = []
    provenance = _initial_projection_provenance(_owner, mode, identity, warnings)
    reader: Any = None
    snapshot = None
    if mode == "main" and identity["has_git"] and identity["main_commit"]:
        try:
            from _knowledge_catalog_builder import LocalMainSnapshot
            snapshot = LocalMainSnapshot(root, "refs/heads/main")
        except (OSError, ValueError, _owner.subprocess.SubprocessError) as exc:
            warnings.append(_owner._diag(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, _owner.codec.Stage.TARGET, "refs/heads/main",
                                  "readable committed refs/heads/main tree", str(exc)[:200]))
    if snapshot is not None:
        reader = _owner._GitReader(snapshot)
    else:
        reader = _owner._WorkspaceReader(root)
    # ADR-0035: the dirty check honors source exclusions read from the bound snapshot, so
    # dirty workspace exclusions never redefine what counts as main authority.
    rules = _owner._exclusion_rules(reader.read(_owner.SOURCE_EXCLUSIONS_PATH))
    relevant = [path for path in identity["changed_paths"] if not _owner._excluded(path, rules)]
    untracked: list[str] = []
    if identity["has_git"]:
        untracked_raw = _owner._git(root, "ls-files", "--others", "--exclude-standard", "-z")
        untracked = sorted({p for p in (untracked_raw or "").split("\0") if p} & set(relevant))
    dirty = bool(relevant) or not identity["status_readable"]
    provenance.update(dirty_workspace=dirty, dirty_tracked_sources=dirty,
                      dirty_tracked_paths=sorted(set(relevant) - set(untracked))[:50],
                      dirty_untracked_paths=untracked[:50])
    trusted = bool(identity["has_git"] and identity["main_commit"] and identity["head_matches_main"] and not dirty)
    if mode == "main":
        if snapshot is not None:
            provenance.update({
                "authority_ref": "refs/heads/main",
                "snapshot_source": "refs/heads/main",
                "snapshot_commit": snapshot.commit,
                "is_main_fact": trusted,
                "trusted_ref_eligible": trusted,
                "can_advance_canonical": trusted,
            })
            if not trusted:
                warnings.append(_owner._diag(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, _owner.codec.Stage.TARGET, "trusted-ref",
                                      "HEAD equals refs/heads/main with clean tracked and untracked authority",
                                      {"head_matches_main": identity["head_matches_main"],
                                       "dirty_workspace": dirty,
                                       "dirty_paths": (sorted(relevant)[:10])}))
        else:
            provenance["authority_ref"] = "local-workspace-fallback"
            warnings.append(_owner._diag(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, _owner.codec.Stage.TARGET, "refs/heads/main",
                                  "committed refs/heads/main snapshot",
                                  "refs/heads/main unavailable; workspace bytes are not main facts"))
    else:
        provenance["snapshot_source"] = "local-workspace"
        provenance["snapshot_commit"] = identity["head_commit"]
        if mode in _owner.WORKSPACE_TOPOLOGY_VIEWS:
            try:
                from _semantic_topology import load_workspace_topology
                topology = load_workspace_topology(root, mode)
                provenance["workspace_topology_identity"] = topology.get("identity")
                provenance["workspace_topology_available"] = bool(topology.get("available"))
            except Exception as exc:  # pragma: no cover - defensive read-only boundary
                warnings.append(_owner._diag(_owner.codec.ReasonCode.DEPENDENCY_UNAVAILABLE, _owner.codec.Stage.TARGET, mode,
                                      "workspace topology view", str(exc)[:200]))
    return reader, provenance, warnings, identity
