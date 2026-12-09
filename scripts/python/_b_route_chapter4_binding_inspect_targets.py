"""Chapter4 binding inspect targets."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _inspect_authority_refs(_owner, root_path, operation_id, diagnostics, envelope, intent, pub_sync_by_path, differences):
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
        actual = _owner._read_bytes(root_path, ref["path"], optional=True)
        actual_sha = _owner.codec.raw_digest(actual) if actual is not None else None
        if ref["path"] in pub_sync_by_path:
            entry = pub_sync_by_path[ref["path"]]
            allowed_shas = (
                {entry["before_sha256"], entry["after_sha256"]}
                if intent is None
                else {entry["after_sha256"]}
            )
            if actual_sha not in allowed_shas:
                diagnostics.append(
                    _owner.codec.Diagnostic(
                        _owner.codec.ReasonCode.INPUT_STALE,
                        _owner.codec.Stage.BUNDLE,
                        operation_id,
                        sorted(x for x in allowed_shas if x is not None),
                        actual_sha,
                        ref["path"],
                    ).to_dict()
                )
            continue
        if actual_sha != ref["raw_digest"]:
            diagnostics.append(
                _owner.codec.Diagnostic(
                    _owner.codec.ReasonCode.INPUT_STALE,
                    _owner.codec.Stage.BUNDLE,
                    operation_id,
                    ref["raw_digest"],
                    actual_sha,
                    ref["path"],
                ).to_dict()
            )


def _inspect_public_refs(_owner, root_path, operation_id, diagnostics, envelope, pub_journal, differences):
    for entry in envelope["frozen"]["refinement"]["public_sync_entries"]:
        cur = _owner._read_bytes(root_path, entry["path"], optional=True)
        cur_sha = _owner.codec.raw_digest(cur) if cur is not None else None
        matches = cur_sha in {entry["before_sha256"], entry["after_sha256"]}
        differences.append(
            {
                "path": entry["path"],
                "verification_mode": "public_sync_raw_bytes",
                "expected_before": entry["before_sha256"],
                "actual": cur_sha,
                "frozen_after": entry["after_sha256"],
                "matches_before": cur_sha == entry["before_sha256"],
            }
        )
        if not matches:
            diagnostics.append(
                _owner.codec.Diagnostic(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.TARGET,
                    operation_id,
                    {"before": entry["before_sha256"], "after": entry["after_sha256"]},
                    cur_sha,
                    entry["path"],
                ).to_dict()
            )


def _inspect_frozen_targets(_owner, root_path, operation_id, envelope, sealed, differences, diagnostics):
    for target in envelope["frozen"]["targets"]:
        cur = _owner._read_bytes(root_path, target["path"], optional=True)
        cur_sha = _owner.codec.raw_digest(cur) if cur is not None else None
        if target["verification_mode"] == "task_definition_projection":
            actual_proj = _owner.records.task_document_digest(target["path"], cur) if cur is not None else None
            matches_before = actual_proj == target["before_projection_digest"]
            matches_after = (
                sealed is not None
                and target["path"] in sealed
                and cur_sha == sealed[target["path"]]["after_digest"]
                and actual_proj == target["after_projection_digest"]
            )
            differences.append(
                {
                    "path": target["path"],
                    "verification_mode": target["verification_mode"],
                    "expected_before_projection": target["before_projection_digest"],
                    "actual_projection": actual_proj,
                    "frozen_after_projection": target["after_projection_digest"],
                    "matches_before": matches_before,
                }
            )
            if not (matches_before or matches_after):
                diagnostics.append(
                    _owner.codec.Diagnostic(
                        _owner.codec.ReasonCode.INPUT_STALE,
                        _owner.codec.Stage.TARGET,
                        operation_id,
                        target["before_projection_digest"],
                        actual_proj,
                        target["path"],
                    ).to_dict()
                )
        else:
            matches_before = cur_sha == target["before_raw_digest"]
            matches_after = (
                sealed is not None
                and target["path"] in sealed
                and cur_sha == sealed[target["path"]]["after_digest"]
            )
            differences.append(
                {
                    "path": target["path"],
                    "verification_mode": target["verification_mode"],
                    "expected_before": target["before_raw_digest"],
                    "actual": cur_sha,
                    "frozen_after": target["after_raw_digest"],
                    "matches_before": matches_before,
                }
            )
            if not (matches_before or matches_after):
                diagnostics.append(
                    _owner.codec.Diagnostic(
                        _owner.codec.ReasonCode.INPUT_STALE,
                        _owner.codec.Stage.TARGET,
                        operation_id,
                        target["before_raw_digest"],
                        cur_sha,
                        target["path"],
                    ).to_dict()
                )


def inspect(_owner, root: Path | str, *, operation_id: str) -> dict[str, Any]:
    """Read-only inspection of a prepared/reserved chapter4_binding operation."""
    root_path = Path(root).resolve()
    envelope = _owner.journal.read_operation(root_path, operation_id=operation_id)
    _owner._require(
        envelope["schema_version"] == _owner.OPERATION_SCHEMA,
        _owner.OPERATION_SCHEMA,
        envelope["schema_version"],
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=operation_id,
    )
    intent = _owner.commit.validate_local(root_path, envelope)
    pub_journal = _owner.validate_public_sync_local(root_path, envelope)
    sealed = _owner.commit._sealed_targets(intent) if intent is not None else None
    differences: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []

    pub_sync_by_path = {
        entry["path"]: entry
        for entry in envelope["frozen"]["refinement"]["public_sync_entries"]
    }
    _inspect_authority_refs(_owner, root_path, operation_id, diagnostics,  envelope, intent, pub_sync_by_path, differences)
    _inspect_public_refs(_owner, root_path, operation_id, diagnostics,  envelope, pub_journal, differences)
    _inspect_frozen_targets(_owner, root_path, operation_id,  envelope, sealed, differences, diagnostics)

    return {
        **_owner._result(envelope),
        "public_sync_phase": None if pub_journal is None else pub_journal["phase"],
        "target_differences": differences,
        "diagnostics": diagnostics,
        "status": "blocked" if diagnostics else "inspected",
        "eligibility": "read-only inspect; reserve and apply revalidate committed 3B+3C and Story 3.3 B eligibility",
    }
