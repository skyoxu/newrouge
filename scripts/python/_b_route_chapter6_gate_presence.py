"""Chapter6 gate presence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def detect_b_route_presence(_owner, root: Path | str, task_id: Any) -> dict[str, Any]:
    """Read-only zero-write detector of B-route governance, artifacts, pending markers, and lease env."""
    root_path = Path(root).resolve()
    tid_int: int | None = None
    if task_id is not None:
        try:
            tid_int = _owner.parse_strict_task_id(task_id)
        except _owner.codec.CodecError:
            tid_int = None

    rdy_preview: dict[str, Any] | None = None
    rec_preview: dict[str, Any] | None = None
    if tid_int is not None:
        rdy_preview = _owner._preview_json(root_path / _owner.ch5_b.DEFAULT_READINESS_DIR / f"task-{tid_int}.json")
        rec_preview = _owner._preview_json(root_path / _owner.ch5_b.DEFAULT_RECONCILIATION_DIR / f"task-{tid_int}.json")
    if rdy_preview is None:
        latest_rdy = _owner._preview_json(root_path / _owner.ch5_b.DEFAULT_READINESS_DIR / "latest.json")
        if latest_rdy is not None and (tid_int is None or str(latest_rdy.get("task_id") or "") == str(tid_int)):
            rdy_preview = latest_rdy
    if rec_preview is None:
        latest_rec = _owner._preview_json(root_path / _owner.ch5_b.DEFAULT_RECONCILIATION_DIR / "latest.json")
        if latest_rec is not None and (tid_int is None or str(latest_rec.get("task_id") or "") == str(tid_int)):
            rec_preview = latest_rec

    base = _owner.ch5_b.detect_repo_b_route_presence(
        root_path,
        tid_int,
        reconciliation=rec_preview,
        readiness=rdy_preview,
    )
    reasons = list(base.get("reasons") or [])
    cap_pending = (root_path / _owner.op_scope.CAP_PENDING).exists()
    if cap_pending:
        reasons.append("capability_apply_pending_present")
    legacy_pending_journal = _owner._has_legacy_pending_journals(root_path)
    if legacy_pending_journal:
        reasons.append("legacy_apply_journal_present")
    b_route_pending_ops = _owner._has_pending_b_route_operations(root_path)
    if b_route_pending_ops:
        reasons.append("b_route_operation_journal_pending")
    pending_journals = bool(legacy_pending_journal or b_route_pending_ops)
    na_labels = _owner._detect_task_na_labels(root_path, tid_int)
    if na_labels:
        reasons.append("non_authoritative_na_labels_present")
    has_lease_env = bool(_owner.os.environ.get(_owner.ENV_LEASE_PATH) or _owner.os.environ.get(_owner.ENV_LEASE_SECRET))
    if has_lease_env:
        reasons.append("chapter6_lease_env_present")
    has_adr_0040 = (root_path / _owner.task_resolver.ADR_0040).exists()

    should_enforce = bool(
        base["has_b_traces"]
        or cap_pending
        or pending_journals
        or na_labels
        or has_lease_env
        or has_adr_0040
    )
    return {
        **base,
        "capability_apply_pending": cap_pending,
        "legacy_apply_journal_present": legacy_pending_journal,
        "pending_journals": pending_journals,
        "na_labels": na_labels,
        "has_lease_env": has_lease_env,
        "has_adr_0040": has_adr_0040,
        "should_enforce_gate": should_enforce,
        "reasons": reasons,
    }
