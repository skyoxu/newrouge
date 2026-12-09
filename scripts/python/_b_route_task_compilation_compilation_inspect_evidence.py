"""Task compilation compilation inspect evidence."""

from __future__ import annotations


def _inspect_compilation_authorities(_owner, root_path, envelope, operation_id, intent, snapshot, diagnostics):
    for ref in envelope["frozen"]["authority_refs"]:
        if intent is not None and ref["path"] == _owner.records.CATALOG_PATH and intent.get("catalog_after") is not None:
            actual_cat = _owner._read_bytes(root_path, _owner.records.CATALOG_PATH, optional=True)
            cat_digest = _owner.codec.raw_digest(actual_cat) if actual_cat is not None else None
            if cat_digest not in {ref["raw_digest"], intent["catalog_after_digest"]}:
                diagnostics.append(
                    _owner.codec.Diagnostic(
                        _owner.codec.ReasonCode.INPUT_STALE,
                        _owner.codec.Stage.BUNDLE,
                        operation_id,
                        ref["raw_digest"],
                        cat_digest,
                        _owner.records.CATALOG_PATH,
                    ).to_dict()
                )
            continue
        try:
            snapshot.ref(ref)
        except _owner.codec.CodecError as err:
            diagnostics.append(err.diagnostic.to_dict())


def _inspect_compilation_targets(_owner, root_path, envelope, operation_id, sealed, differences, diagnostics):
    for target in envelope["frozen"]["targets"]:
        current = _owner._read_bytes(root_path, target["path"], optional=True)
        digest = _owner.codec.raw_digest(current) if current is not None else None
        if target["verification_mode"] == "task_definition_projection":
            actual_proj = _owner.records.task_document_digest(target["path"], current) if current is not None else None
            matches_before = actual_proj == target["before_projection_digest"]
            matches_after = (
                sealed is not None
                and target["path"] in sealed
                and digest == sealed[target["path"]]["after_digest"]
                and actual_proj == target["after_projection_digest"]
            )
            matches = matches_before or matches_after
            row = {
                "path": target["path"],
                "verification_mode": target["verification_mode"],
                "expected_before_projection": target["before_projection_digest"],
                "actual_projection": actual_proj,
                "actual_raw_digest": digest,
                "frozen_after_projection": target["after_projection_digest"],
                "matches_before": matches_before,
            }
            differences.append(row)
            if not matches:
                diagnostics.append(
                    _owner.codec.Diagnostic(
                        _owner.codec.ReasonCode.INPUT_STALE,
                        _owner.codec.Stage.TARGET,
                        operation_id,
                        target["before_projection_digest"],
                        actual_proj,
                        _owner.journal._operation_ref(operation_id),
                    ).to_dict()
                )
        else:
            matches_before = digest == target["before_raw_digest"]
            matches_after = (
                sealed is not None
                and target["path"] in sealed
                and digest == sealed[target["path"]]["after_digest"]
            )
            matches = matches_before or matches_after
            row = {
                "path": target["path"],
                "verification_mode": target["verification_mode"],
                "expected_before": target["before_raw_digest"],
                "actual": digest,
                "frozen_after": target["after_raw_digest"],
                "matches_before": matches_before,
            }
            differences.append(row)
            if not matches:
                diagnostics.append(
                    _owner.codec.Diagnostic(
                        _owner.codec.ReasonCode.INPUT_STALE,
                        _owner.codec.Stage.TARGET,
                        operation_id,
                        target["before_raw_digest"],
                        digest,
                        _owner.journal._operation_ref(operation_id),
                    ).to_dict()
                )
