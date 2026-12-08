"""Task compilation build preview evidence."""

from __future__ import annotations

from _b_route_task_compilation_build_state import CompilationBuildState
from pathlib import Path


def _open_compilation_snapshot(_owner, state: CompilationBuildState) -> None:
    state.root = Path(state.root).resolve()
    _owner.journal.validate_operation_request(state.request)
    _owner._require(
        state.request.get("schema_version") == _owner.REQUEST_SCHEMA and state.request.get("producer") == _owner.PRODUCER,
        _owner.REQUEST_SCHEMA,
        state.request.get("schema_version"),
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
    )
    state.operation_id = _owner._validate_file_id(state.request["operation_id"], "operation_id")
    state.plan_id = _owner._validate_file_id(state.request["plan_id"], "plan_id")
    state.scope_id = state.request["scope_id"]
    _owner.codec.validate_business_id(state.scope_id)

    # Check legacy pending markers before doing anything.
    _owner.op_scope._legacy_pending(state.root, None)

    state.snapshot = _owner.CompilationSnapshot(state.root)


def _read_bound_compilation_preview(_owner, state: CompilationBuildState) -> None:
    state.preview_ref = state.request["preview_ref"]
    _owner._require(
        state.preview_ref["schema_version"] == _owner.task_preview.SCHEMA,
        _owner.task_preview.SCHEMA,
        state.preview_ref["schema_version"],
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
    )
    state.preview_doc = state.snapshot.ref(state.preview_ref)
    _owner._require(
        state.preview_doc.get("ok") is True and state.preview_doc.get("stable") is True,
        "ok=True and stable=True 3.1 task-change preview",
        {"ok": state.preview_doc.get("ok"), "stable": state.preview_doc.get("stable")},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        resume_ref=state.preview_ref["path"],
    )
    _owner._require(
        _owner._preview_digest_of(state.preview_doc) == state.preview_doc.get("preview_digest"),
        state.preview_doc.get("preview_digest"),
        _owner._preview_digest_of(state.preview_doc),
        _owner.codec.ReasonCode.DIGEST_MISMATCH,
        resume_ref=state.preview_ref["path"],
    )
    _owner._require(
        state.preview_doc.get("plan_id") == state.plan_id
        and state.preview_doc.get("scope_id") == state.scope_id
        and state.preview_doc.get("audit_ref") == state.request["audit_ref"]["path"],
        "request plan_id/scope_id/audit_ref matching 3.1 preview",
        {"plan_id": state.preview_doc.get("plan_id"), "scope_id": state.preview_doc.get("scope_id"), "audit_ref": state.preview_doc.get("audit_ref")},
        _owner.codec.ReasonCode.CONFLICT,
        resume_ref=state.preview_ref["path"],
    )
    state.snapshot.ref(state.request["audit_ref"])

    state.protection_ref = state.request.get("protection_ref")
    state.manifest_ref = state.request.get("manifest_ref")
    state.change_intents_ref = state.request.get("change_intents_ref")
    if state.protection_ref is not None:
        state.snapshot.ref(state.protection_ref)
    if state.manifest_ref is not None:
        state.snapshot.ref(state.manifest_ref)
        if state.preview_doc.get("manifest_baseline") is not None:
            _owner._require(
                state.preview_doc["manifest_baseline"]["path"] == state.manifest_ref["path"]
                and state.preview_doc["manifest_baseline"]["raw_digest"] == state.manifest_ref["raw_digest"],
                "manifest_ref matching 3.1 preview manifest_baseline",
                state.manifest_ref["path"],
                _owner.codec.ReasonCode.INPUT_STALE,
            )
    if state.change_intents_ref is not None:
        state.snapshot.ref(state.change_intents_ref)


def _verify_live_compilation_preview(_owner, state: CompilationBuildState) -> None:
    with _owner.commit.read_operation_context(state.read_op):
        live_preview = _owner.task_preview.preview_task_changes(
            state.root,
            plan_id=state.plan_id,
            scope_id=state.scope_id,
            audit_ref=state.request["audit_ref"]["path"],
            protection_ref=state.protection_ref["path"] if state.protection_ref is not None else None,
            manifest_ref=state.manifest_ref["path"] if state.manifest_ref is not None else None,
            change_intents_ref=state.change_intents_ref["path"] if state.change_intents_ref is not None else None,
        )
    _owner._require(
        isinstance(live_preview.get("source_audit"), dict)
        and live_preview["source_audit"].get("planning_eligible") is True,
        "planning_eligible=True 3A source audit proof",
        live_preview.get("diagnostics"),
        _owner.codec.ReasonCode.UNPUBLISHED,
        resume_ref=state.request["audit_ref"]["path"],
    )
    _owner._verify_preview_equivalence(state.preview_doc, live_preview, preview_path=state.preview_ref["path"])
    triplet_paths_cf = {p.casefold() for p in _owner.TRIPLET.values()}
    for obs_row in live_preview.get("observations", []):
        if isinstance(obs_row, dict) and isinstance(obs_row.get("path"), str):
            obs_path = obs_row["path"]
            if obs_path.casefold() not in triplet_paths_cf and not (
                obs_path.startswith("logs/")
                and (
                    "/raw/" in obs_path
                    or "/steps/" in obs_path
                    or "/reservations/" in obs_path
                    or "/budget-permits/" in obs_path
                )
            ):
                state.snapshot.read(obs_path, optional=True)
