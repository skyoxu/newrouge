"""Chapter6 gate internal gate."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _legacy_only_internal_gate_result(_owner, tid, operation, consumer, started):
    elapsed = round(max(0.0, _owner.time.monotonic() - started), 6)
    return {
        "schema_version": _owner.SCHEMA,
        "ok": True,
        "stable": True,
        "execution_allowed": True,
        "task_id": tid,
        "operation": operation,
        "consumer": consumer,
        "route": "explicit_not_enabled_a",
        "legacy_a_passthrough": True,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "reason": "legacy_synthetic_passthrough",
        "return_stage": None,
        "lock_mode": "none",
        "uses_global_writer_lock": False,
        "input_set_digest": None,
        "applicable_set_digest": None,
        "scope_ids": [],
        "plan_refs": [],
        "binding_refs": [],
        "readiness": None,
        "closure_allowed": True,
        "requires_chapter6_reverification": False,
        "old_done_covers_new_obligations": False,
        "self_done_required": False,
        "stage5_summary": None,
        "readiness_path": None,
        "reconciliation_path": None,
        "reconciliation_sha256": None,
        "milestone_handoff_paths": [],
        "metrics": {
            "active_elapsed_seconds": elapsed,
            "model_invocation_count": 0,
            "reused": False,
        },
        "diagnostics": [],
        "report_path": None,
        **_owner.INVARIANT_FLAGS,
    }


def enforce_internal_script_gate(
    _owner, root: Path | str, task_id: Any, *, consumer: str, operation: str | None,
) -> dict[str, Any]:
    """Enforce the unified Chapter 6 gate on internal scripts and CLI subcommands.

    - Always validates strict ASCII positive integer task_id.
    - When the repo has any B-route trace, B readiness/reconciliation marker,
      pending apply marker/journal, non-authoritative N/A label, lease env var,
      or ADR-0040, runs the full unified gate (including parent lease
      verification when ENV_LEASE_* is set).
    - On synthetic legacy-only unit-test temp repos with zero B traces and no
      ADR-0040, returns a clean legacy passthrough without writing any files.
    """
    started = _owner.time.monotonic()
    try:
        root_path = _owner.task_resolver._validate_root(Path(root))
        tid = _owner.parse_strict_task_id(task_id)
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        return _owner._blocked_result(
            task_id=None,
            operation=operation,
            consumer=consumer,
            lock_mode="none",
            route="blocked",
            reason_code=d["reason_code"],
            reason=f"invalid_arguments:{d['reason_code']}",
            return_stage=_owner._extract_return_stage_from_diag(d, default="5"),
            diagnostics=[d],
            started=started,
        )

    presence = _owner.detect_b_route_presence(root_path, tid)
    if not presence["should_enforce_gate"]:
        return _legacy_only_internal_gate_result(_owner, tid, operation, consumer, started)

    # If parent lease env vars are present, verify them strictly (rejecting forged env vars!).
    env_path = _owner.os.environ.get(_owner.ENV_LEASE_PATH)
    env_secret = _owner.os.environ.get(_owner.ENV_LEASE_SECRET)
    expected_digest: str | None = None
    if env_path is not None or env_secret is not None:
        try:
            receipt = _owner._verify_inherited_lease_receipt(
                root_path,
                tid,
                str(env_path or ""),
                str(env_secret or ""),
            )
            expected_digest = receipt["input_set_digest"]
        except _owner.codec.CodecError as err:
            d = err.diagnostic.to_dict()
            if d.get("entity_id") is None:
                d["entity_id"] = str(tid)
            return _owner._blocked_result(
                task_id=tid,
                operation=operation,
                consumer=consumer,
                lock_mode="scope",
                route="blocked",
                reason_code=d["reason_code"],
                reason=f"invalid_parent_lease:{d['reason_code']}",
                return_stage=_owner._extract_return_stage_from_diag(d, default="5"),
                diagnostics=[d],
                started=started,
            )

    return _owner.evaluate_chapter6_gate(
        root_path,
        tid,
        operation=operation,
        expected_input_set_digest=expected_digest,
        consumer=consumer,
        lock_mode="none",
        check_legacy_a_obligations=True,
        enforce_eligibility=(consumer != "mvg_obligations"),
    )


def format_gate_block_message(_owner, consumer: str, gate_result: dict[str, Any]) -> str:
    """Format a uniform machine-parseable block message for CLI and internal scripts."""
    reason_code = gate_result.get("reason_code") or "conflict"
    return_stage = gate_result.get("return_stage") or "5"
    reason = gate_result.get("reason") or "blocked"
    return (
        f"[{consumer}] BLOCKED by b-route-chapter6-gate: "
        f"reason_code={reason_code} return_stage={return_stage} reason={reason}"
    )
