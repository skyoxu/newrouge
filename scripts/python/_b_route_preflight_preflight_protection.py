"""Preflight protection."""

from __future__ import annotations

def _load_protection(_owner, observations, source, epics, diagnostics):
    value = observations.json(source)
    if type(value) is not dict or value.get("document_version") != _owner.PROTECTION_VERSION:
        _owner.fail(_owner.codec.ReasonCode.UNKNOWN_SCHEMA, source, _owner.PROTECTION_VERSION,
             value.get("document_version") if type(value) is dict else type(value).__name__)
    definition = value.get("definition", {})
    if not isinstance(definition, dict):
        _owner.fail(_owner.codec.ReasonCode.INVALID_TYPE, source, "definition object", type(definition).__name__)
    if (definition.get("projection_codec") != _owner.codec.PROJECTION_CODEC
            or definition.get("content_codec") != _owner.codec.CODEC_VERSION
            or definition.get("mutable_allowlist") != ["Task.status", "Task.subtasks[].status"]):
        _owner.fail(_owner.codec.ReasonCode.UNKNOWN_CODEC_VERSION, source, "Story 1.5 exact definition projection", definition)
    if not _owner.protection._same_json(value.get("authorization"), _owner.protection.AUTHORIZATION):
        _owner.fail(_owner.codec.ReasonCode.CONFLICT, source, _owner.protection.AUTHORIZATION, value.get("authorization"))
    for key in ("inventory_ref", "snapshot_ref", "task_definitions_ref", "triplet_definition_ref",
                "raw_archive_index_ref", "frozen_a_candidates_ref", "historical_inventory_ref"):
        if key in value:
            _owner.owned(value[key], observations)
    if type(value.get("manifest_refs")) is not list:
        _owner.fail(_owner.codec.ReasonCode.INVALID_TYPE, source, "manifest_refs array", value.get("manifest_refs"))
    for reference in value.get("rules_refs", []):
        if type(reference) is not dict or not {"path", "raw_digest"} <= set(reference):
            _owner.fail(_owner.codec.ReasonCode.INVALID_REFERENCE, source, "rule identity", reference)
        _owner._binding({key: reference[key] for key in ("path", "raw_digest")}, observations)
    if type(value.get("review")) is not dict or "evidence_ref" not in value["review"]:
        _owner.fail(_owner.codec.ReasonCode.INVALID_REFERENCE, source, "external review locator", "missing review")
    _owner.owned(value["review"]["evidence_ref"], observations)
    snapshot_ref, inv_ref = value.get("snapshot_ref"), value.get("inventory_ref")
    if snapshot_ref is None or inv_ref is None:
        _owner.fail(_owner.codec.ReasonCode.MISSING_REQUIRED_FIELD, source, "snapshot and inventory references", None)
    snapshot_path = snapshot_ref["ref"].split("#", 1)[0]
    snapshot, report, original_raw = _owner.protection._load_snapshot(observations.root, snapshot_path)
    parent = snapshot_path.rsplit("/", 1)[0] + "/" if "/" in snapshot_path else ""
    observations.read(parent + "inventory.json")
    for row in snapshot["raw_files"]:
        if row["exists"]:
            archived = observations.read(parent + row["artifact"])
            if _owner.codec.raw_digest(archived) != row["raw_digest"]:
                _owner.fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, row["path"], row["raw_digest"], _owner.codec.raw_digest(archived))
    def archived_read(source):
        source = _owner.path(source)
        if source not in original_raw:
            _owner.fail(_owner.codec.ReasonCode.FILE_NOT_FOUND, source, "verified archived original bytes", None)
        return original_raw[source]
    for reference in value["manifest_refs"]:
        _owner.resolve_owned_ref(reference, read_bytes=archived_read,
            contract_sources=lambda: {key: raw for key, raw in original_raw.items()
                if key.startswith("Game.Core/Contracts/") and key.endswith(".cs")}, path_key=_owner.path)
    if report.get("epics") != epics or snapshot["inventory"]["raw_digest"] != inv_ref["files"][0]["raw_digest"]:
        _owner.fail(_owner.codec.ReasonCode.CONFLICT, source, "same explicit epics and archived inventory", "different bound inputs")
    for row in report["inputs"]:
        data = observations.read(row["path"], optional=True)
        actual = _owner.codec.raw_digest(data) if data is not None else None
        # Status progress is allowed; all other current differences are displayed
        # separately. Historical incomplete evidence remains a real blocker.
        if actual != row["raw_sha256"] and row["exists"] and data is None:
            diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.BUNDLE,
                expected={"path": row["path"], "value": row["raw_sha256"]},
                actual="required original missing", resume_ref=row["path"]).to_dict())
    zero_task_manifest_absence = (not snapshot["tasks"] and not snapshot["cumulative"]
        and bool(report["diagnostics"]) and all(row.get("severity") != "error" or row.get("code") == "missing-manifests"
            for row in report["diagnostics"]))
    if snapshot["capture_complete"] is not True and not zero_task_manifest_absence:
        diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, _owner.codec.Stage.BUNDLE,
            expected="complete protection capture", actual=report["diagnostics"], resume_ref=snapshot_path).to_dict())
    for row in report["inputs"]:
        if row["exists"] is False and any(item.get("severity") == "error" and isinstance(item.get("location"), str)
                                          and item["location"].split("#", 1)[0] == row["path"] for item in report["diagnostics"]):
            diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.BUNDLE,
                expected={"path": row["path"], "value": "required historical original"},
                actual=None, resume_ref=row["path"]).to_dict())
    return value, snapshot, report
