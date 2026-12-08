"""Task resolver diagnostics."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _diag(
    _owner, code: codec.ReasonCode, *, stage: codec.Stage, entity_id: str | None, expected: Any,
    actual: Any, resume_ref: str | None,
) -> dict[str, Any]:
    return _owner.codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ).to_dict()


def _fail(
    _owner, code: codec.ReasonCode, *, stage: codec.Stage, entity_id: str | None, expected: Any,
    actual: Any, resume_ref: str | None,
) -> None:
    raise _owner.codec.CodecError(
        _owner.codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref)
    )


def _base_result(_owner, task_id: int | None, operation: str | None) -> dict[str, Any]:
    return {
        "schema_version": _owner.SCHEMA,
        "ok": False,
        "stable": False,
        "task_id": task_id,
        "operation": operation,
        "route": "blocked",
        "governance_state": "blocked",
        "route_required": None,
        "policy_ref": None,
        "catalog_ref": None,
        "origins_ref": None,
        "authority_ref": None,
        "task_definition_digest": None,
        "task_view_refs": [],
        "plan_refs": [],
        "binding_refs": [],
        "source_refs": [],
        "resolved_definitions": [],
        "dispositions": [],
        "applicable_flow_closure": [],
        "applicable_requirements": [],
        "applicable_obligations": [],
        "applicable_implementation_objects": [],
        "applicable_scope_ids": [],
        "applicable_set_digest": None,
        "non_flow_summary": {
            "has_non_flow_dispositions": False,
            "dispositions_by_kind": {
                "flow": 0,
                "other_verification": 0,
                "deferred": 0,
                "source_gap": 0,
            },
            "free_label_exemption_allowed": False,
            "detected_non_authoritative_labels": [],
            "downstream_definition_check_required": False,
            "downstream_impact_check_required": False,
        },
        "frozen_a_boundary": None,
        "pending_summary": {
            "legacy_pending_clear": False,
            "blocking_operations": [],
            "non_overlapping_unapplied_operations": [],
        },
        **_owner.AUTHORIZATION_FLAGS,
        "authorization": dict(_owner.AUTHORIZATION_FLAGS),
        "report_path": None,
        "diagnostics": [],
    }


def _validate_root(_owner, root: Path) -> Path:
    root_path = Path(root).absolute()
    try:
        for ancestor in reversed((root_path, *root_path.parents)):
            _owner.inventory.no_reparse(ancestor)
        if not root_path.is_dir():
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_ARGUMENT,
                stage=_owner.codec.Stage.PATH,
                expected="existing repository root directory",
                actual=str(root),
            )
    except _owner.codec.CodecError:
        raise
    except (OSError, ValueError) as error:
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            expected="safe contained repository root directory",
            actual=type(error).__name__,
        )
    return root_path


def _validate_operation(_owner, operation: Any) -> str | None:
    if operation is None:
        return None
    if type(operation) is not str or not operation.strip() or operation != operation.strip():
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            stage=_owner.codec.Stage.CONTENT,
            expected="nonempty unpadded operation string or null",
            actual=operation,
        )
    return operation
