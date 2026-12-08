"""Entrypoint parity evaluate report."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_entrypoint_parity_evaluate_inputs as _evaluate_inputs


def _compare_entrypoint_decisions(_owner, entrypoints):
    cli_row = entrypoints["cli"]
    parity_fields = (
        "route",
        "admitted",
        "public_reason_code",
        "blocked_by",
        "return_stage",
        "applicable_set_digest",
        "input_set_digest",
        "scope_ids",
        "flow_completed",
        "default_b_enabled",
        "self_done_required",
        "fabricated_manifest",
        "fabricated_business_api",
    )
    mismatches: list[dict[str, Any]] = []
    for field in parity_fields:
        expected_val = cli_row[field]
        for ep_name in ("direct", "resume", "route", "page"):
            actual_val = entrypoints[ep_name][field]
            if actual_val != expected_val:
                mismatches.append(
                    {
                        "field": field,
                        "reference_entrypoint": "cli",
                        "expected": expected_val,
                        "entrypoint": ep_name,
                        "actual": actual_val,
                    }
                )
    return mismatches


def _assemble_entrypoint_parity_report(
    _owner,
    root_path,
    before_pointers,
    cli_payload,
    mismatches,
    entrypoints,
    validated_tid,
    validated_op,
    started,
):
    cli_row = entrypoints["cli"]
    pointers_ok, mutated_pointers, _after = _owner._diff_publication_pointers(root_path, before_pointers)
    diags: list[dict[str, Any]] = list(cli_payload.get("diagnostics") or [])
    if mismatches:
        diags.append(
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(validated_tid),
                expected="identical normalized decision across cli/direct/resume/route/page",
                actual={"mismatches": mismatches},
                resume_ref="docs/workflows/b-route-entrypoint-parity.md",
            )
        )
    if not pointers_ok:
        diags.append(
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(validated_tid),
                expected="zero publication pointer mutation during parity inspection",
                actual={"mutated_pointers": mutated_pointers},
                resume_ref="docs/workflows/project-health-knowledge.md",
            )
        )

    parity_ok = len(mismatches) == 0 and pointers_ok
    return {
        "schema_version": _owner.SCHEMA,
        "ok": parity_ok,
        "parity_ok": parity_ok,
        "task_id": validated_tid,
        "operation": validated_op,
        "route": cli_row["route"],
        "route_required": cli_row.get("route_required"),
        "admitted": cli_row["admitted"],
        "public_reason_code": cli_row["public_reason_code"],
        "reason_code": cli_row["public_reason_code"],
        "blocked_by": cli_row["blocked_by"],
        "return_stage": cli_row["return_stage"],
        "applicable_set_digest": cli_row["applicable_set_digest"],
        "input_set_digest": cli_row["input_set_digest"],
        "scope_ids": cli_row["scope_ids"],
        "readiness_invalidated": cli_row["readiness_invalidated"],
        "entrypoints": entrypoints,
        "mismatches": mismatches,
        "publication_pointers_preserved": pointers_ok,
        "flow_completed": False,
        "self_done_required": cli_row["self_done_required"],
        "report_path": None,
        "diagnostics": diags,
        "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
        **_owner.INVARIANT_FLAGS,
    }


def evaluate_entrypoint_parity(
    _owner,
    root: Path | str,
    *,
    task_id: Any,
    operation: str | None,
) -> dict[str, Any]:
    """Evaluate normalized decision and pre-effect rejection parity across all 5 real entrypoints."""
    started = _owner.time.monotonic()
    arguments, rejection = _evaluate_inputs._validate_parity_arguments(_owner, root, task_id, operation, started)
    if rejection is not None:
        return rejection
    root_path, validated_tid, validated_op = arguments

    before_pointers = _owner._snapshot_publication_pointers(root_path)

    entrypoints, cli_payload = _evaluate_inputs._observe_live_entrypoints(_owner, root_path, validated_tid, validated_op)
    mismatches = _compare_entrypoint_decisions(_owner, entrypoints)
    return _assemble_entrypoint_parity_report(_owner,
        root_path, before_pointers, cli_payload, mismatches, entrypoints, validated_tid, validated_op, started,
    )
