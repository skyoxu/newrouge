"""Preflight current inventory."""

from __future__ import annotations

def _native_diagnostics(_owner, current, epics, *, lawful_absence, view):
    """Adapt native findings to the unique six-field diagnostic contract."""
    diagnostics = []
    locations = {}
    for row in current["task_and_manifest_references"]:
        if row.get("path"):
            locations.setdefault(row["path"], []).append((row["owner_file"], row["json_pointer"],
                row.get("master_id") if row.get("master_id") is not None else row.get("task_id")))
    for index, source in enumerate(current["canonical_inputs"] or []):
        locations.setdefault(source, []).append((epics, "/frontmatter/inputDocuments/" + str(index), None))
    source_set = current["source_set"]["document"]
    if type(source_set) is dict and type(source_set.get("active_sources")) is list:
        for index, source in enumerate(source_set["active_sources"]):
            if type(source) is str:
                locations.setdefault(source, []).append((_owner.inventory.SOURCE_SET, "/active_sources/" + str(index), None))
    for issue in current["diagnostics"]:
        if issue["severity"] != "error" or lawful_absence and issue["code"] == "missing-manifests":
            continue
        reason = {"missing-input": _owner.codec.ReasonCode.FILE_NOT_FOUND,
            "invalid-json": _owner.codec.ReasonCode.INVALID_JSON,
            "invalid-reference": _owner.codec.ReasonCode.INVALID_REFERENCE,
            "invalid-reference-locator": _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            "unsafe-or-unreadable-input": _owner.codec.ReasonCode.READ_ERROR,
            "git-drift-within-pass": _owner.codec.ReasonCode.FILE_CHANGED}.get(
                issue["code"], _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED)
        source = issue["location"]
        for owner, pointer, entity in locations.get(source, [(source, "", None)]):
            diagnostics.append(_owner.codec.Diagnostic(reason, _owner.codec.Stage.BUNDLE,
                str(entity) if entity is not None else None,
                {"path": source, "owner_file": owner, "json_pointer": pointer,
                 "value": f"valid {view} input under the native owning rules"},
                {"code": issue["code"], "message": issue["message"]},
                owner + ("#" + pointer if pointer else "")).to_dict())
    return diagnostics


def _current_inventory(_owner, observations, epics, *, zero_task_manifest_absence):
    """Reuse the Story 1.1 owner for the current closure, not the old archive.

    Snapshot owns epics/source-set resolution, Task locators, discovery and
    cumulative manifest validation. The preflight only adapts its observations
    and diagnostics to the shared six-field interface.
    """
    current = _owner.inventory.Snapshot(observations.root, epics).collect()
    diagnostics = []
    for row in current["inputs"]:
        try:
            raw = observations.read(row["path"], optional=True)
            actual = _owner.codec.raw_digest(raw) if raw is not None else None
            if actual != row["raw_sha256"]:
                _owner.fail(_owner.codec.ReasonCode.FILE_CHANGED, row["path"], row["raw_sha256"], actual)
        except _owner.codec.CodecError as error:
            diagnostics.append(error.diagnostic.to_dict())
    lawful_absence = (zero_task_manifest_absence and not current["manifests"]
        and not _owner.protection._join(current["tasks"]["documents"])[0])
    diagnostics.extend(_owner._native_diagnostics(current, epics, lawful_absence=lawful_absence, view="current"))
    closure = {"inputs": [{"path": row["path"], "exists": row["exists"], "raw_digest": row["raw_sha256"]}
                          for row in current["inputs"]],
        "discovery": [list(row) for row in current["discovery"]], "canonical_inputs": current["canonical_inputs"],
        "source_set": current["source_set"], "references": current["task_and_manifest_references"],
        "manifest_paths": [row["path"] for row in current["manifests"]]}
    summary = {"content_identity": _owner.codec.canonical_digest(closure),
        "input_paths": [row["path"] for row in current["inputs"]],
        "canonical_source_paths": current["canonical_inputs"],
        "active_source_paths": current["source_set"]["resolved_active_sources"],
        "manifest_paths": closure["manifest_paths"], "references": closure["references"],
        "lawful_absences": ["no cumulative Task manifest in a verified original zero-Task repository"]
            if lawful_absence else [], "owning_diagnostics": current["diagnostics"]}
    return current, summary, diagnostics
