"""Observability journal observation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _record_apply_journal_replay(_owner, agg, data, status, phase, replay, rel, sha, op_id):
    targets = _owner._extract_journal_targets(data)
    all_match_after = False
    if targets:
        matched = 0
        checked = 0
        for trel, after_sha in targets:
            if after_sha is None:
                continue
            checked += 1
            try:
                tpath = _owner.inventory.safe_input(agg.root, trel, allow_logs=True)
                _owner.inventory.no_reparse(tpath)
                if tpath.is_file() and _owner._sha256_bytes(tpath.read_bytes()) == after_sha:
                    matched += 1
            except (ValueError, OSError):
                pass
        all_match_after = (checked > 0 and matched == checked)

    if replay in ("noop", "idempotent_noop") or data.get("idempotent_noop") is True or (status == "complete" and all_match_after):
        decision = "idempotent_noop"
        reason = str(data.get("reason") or "target_bytes_match_after_sha256")
    elif status in ("conflict", "blocked", "failed", "pending") or phase == "pending" or replay in ("conflict", "conflict_blocked"):
        decision = "conflict_blocked"
        reason = str(data.get("reason") or status or phase or "conflict_or_pending_journal")
    else:
        decision = "applied"
        reason = str(data.get("reason") or status or "journal_applied")

    target_key = ",".join(sorted(t[0] for t in targets)) if targets else rel
    agg.add_apply_journal_record(
        {
            "reuse_class": "apply_idempotent_noop",
            "operation_id": op_id,
            "phase": phase,
            "target_path": target_key,
            "journal_locator": _owner._locator(rel, sha),
            "decision": decision,
            "reason": reason,
            "original_locator": _owner._locator(rel, sha),
        },
        target_path=target_key,
        phase=phase,
    )


def _extract_journal_targets(_owner, data: dict[str, Any]) -> list[tuple[str, str | None]]:
    targets: list[tuple[str, str | None]] = []
    for key in ("entries", "targets"):
        rows = data.get(key)
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    trel = row.get("path") or row.get("target_path")
                    after_sha = row.get("after_sha256")
                    if isinstance(trel, str) and trel.strip():
                        targets.append((trel.strip(), after_sha if isinstance(after_sha, str) else None))
                elif isinstance(row, str) and row.strip():
                    targets.append((row.strip(), None))
    if not targets and isinstance(data.get("target_path"), str) and data["target_path"].strip():
        targets.append((data["target_path"].strip(), data.get("after_sha256") if isinstance(data.get("after_sha256"), str) else None))
    return targets


def _ingest_apply_journal(_owner, agg: _Aggregator, path: Path, *, default_op_id: str | None) -> None:
    """Inspect a journal/operation record read-only and classify Class 2 apply_idempotent_noop."""
    data, sha, rel = _owner._read_strict_json(agg, path)
    if data is None:
        return
    op_id = str(data.get("operation_id") or default_op_id or path.stem)
    sv = str(data.get("schema_version") or "")
    stage = "3C" if "task-compilation" in sv or "task-preview" in rel else (
        "4" if "chapter4" in sv or "chapter4" in rel else (
            "5" if "stage5" in sv or "stage5" in rel or "chapter5" in rel else "3B"
        )
    )
    scope_id = data.get("scope_id") if isinstance(data.get("scope_id"), str) else None
    if not agg.matches_filters(
        operation_or_run_id=op_id,
        scope_or_flow_id=scope_id,
        stage=stage,
        task_id=data.get("task_id"),
    ):
        return

    status = str(data.get("status") or "").lower()
    phase = str(data.get("phase") or ("pending" if path.name.endswith(".pending.json") else status or "unknown")).lower()
    replay = str(data.get("replay_decision") or data.get("apply_decision") or data.get("decision") or "").lower()

    is_journal = (
        sv == "newrouge.planning-apply-journal.v1"
        or "apply-journal" in path.name
        or path.name.endswith(".pending.json")
        or "b-route-operations" in rel
        or sv.endswith("-operation.v1")
        or sv.endswith("-operation.v2")
        or sv.endswith("public-sync.v1")
        or sv.endswith("public-sync.v1.pending")
    )

    newly_added = agg.add_event(
        raw_event=None,
        operation_or_run_id=op_id,
        scope_or_flow_id=scope_id,
        stage=stage,
        attempt=_owner._normalize_attempt(
            data.get("attempt") if data.get("attempt") is not None else data.get("revision"),
            default=1,
        ),
        event_type=str(data.get("event_type") or data.get("operation_kind") or sv or "governed_operation"),
        status=status or ("pending" if path.name.endswith(".pending.json") else "ok" if data.get("ok") else "unknown"),
        executor={"producer": "b-route-commit", "runner": None, "consumer": "b-route-catalog"},
        original_locator=_owner._locator(rel, sha),
        observed_active_elapsed_seconds=_owner._active_elapsed_from_payload(data),
        paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(data),
        reuse_refs=[{"reuse_class": "apply_idempotent_noop", "operation_id": op_id}] if is_journal else [],
        return_stage=data.get("return_stage") if isinstance(data.get("return_stage"), str) else None,
        termination_reason=data.get("termination_reason") or data.get("reason") or data.get("reason_code"),
        task_id=data.get("task_id"),
    )
    if not newly_added:
        return

    agg.ingest_payload_diagnostics(data, rel=rel, sha=sha, entity=op_id)
    agg.inspect_quality_floor(data, rel=rel, sha=sha, entity=op_id)

    if is_journal:
        _record_apply_journal_replay(_owner, agg, data, status, phase, replay, rel, sha, op_id)
