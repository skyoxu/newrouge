"""Observability coverage reuse."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_observability_coverage_commit as _coverage_commit


def _read_runtime_build_reuse(
    _owner,
    agg,
    data,
    run_id,
    rel,
    sha,
    run_timestamps,
    bp_local,
    pending_conflicts,
    pending_runtime_reuse,
    reuse_refs,
):
    ba = data.get("build_artifacts") if isinstance(data.get("build_artifacts"), dict) else {}
    for kind, exec_key, reuse_key in (
        ("dotnet_build", "dotnet_build_executed", "dotnet_build_reused"),
        ("godot_prewarm", "godot_prewarm_executed", "godot_prewarm_reused"),
    ):
        entry = ba.get(kind)
        if not isinstance(entry, dict):
            continue
        if entry.get("reused") is True:
            cross_hit = _owner._is_cross_class_runtime_claim(entry)
            if cross_hit is not None:
                pending_conflicts.append(_owner._make_diag(
                    _owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, f"{run_id}:{kind}",
                    "runtime build/prewarm reuse evidence only (cross-class proof forbidden)",
                    cross_hit, rel, original_locator=_owner._locator(rel, sha), explicit_category="conflict",
                ))
                pending_runtime_reuse.append({
                    "reuse_class": "runtime_build_and_test_reuse",
                    "run_id": run_id,
                    "receipt_locator": _owner._locator(rel, sha),
                    "reused_from_run_id": entry.get("reused_from_run_id") or entry.get("source_run_id"),
                    "kind": kind,
                    "original_executed_at": entry.get("original_executed_at") or entry.get("built_at"),
                    "decision": "rejected",
                    "reason": f"cross_class_reuse_forbidden:{cross_hit}",
                })
                continue
            orig_b_ts = entry.get("original_executed_at") or entry.get("built_at")
            if isinstance(orig_b_ts, str) and orig_b_ts.strip() and orig_b_ts.strip() in run_timestamps and entry.get("reused_from_run_id") != run_id:
                pending_conflicts.append(_owner._make_diag(
                    _owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, f"{run_id}:{kind}",
                    "preserved original_executed_at distinct from reusing run timestamp",
                    {"original_executed_at": orig_b_ts, "run_timestamps": sorted(run_timestamps)},
                    rel, original_locator=_owner._locator(rel, sha), explicit_category="conflict",
                ))
                agg.original_timestamps_preserved = False
            bp_local[reuse_key] += 1
            rec = {
                "reuse_class": "runtime_build_and_test_reuse",
                "run_id": run_id,
                "receipt_locator": _owner._locator(rel, sha),
                "reused_from_run_id": entry.get("reused_from_run_id") or entry.get("source_run_id"),
                "kind": kind,
                "original_executed_at": orig_b_ts,
                "decision": "reused",
                "reason": entry.get("reason") or f"{kind}_identity_matched",
            }
            pending_runtime_reuse.append(rec)
            reuse_refs.append({"reuse_class": "runtime_build_and_test_reuse", "kind": kind, "reused_from_run_id": rec["reused_from_run_id"]})
        elif entry.get("executed") is True or entry.get("status") in ("ok", "passed", "built", "executed"):
            bp_local[exec_key] += 1


def _read_runtime_test_reuse(
    _owner,
    agg,
    data,
    run_id,
    rel,
    sha,
    snapshot_digest,
    run_timestamps,
    pending_conflicts,
    pending_tests,
    pending_runtime_reuse,
    reuse_refs,
):
    for item in data.get("executed_tests", []) if isinstance(data.get("executed_tests"), list) else []:
        if not isinstance(item, dict):
            continue
        selector = str(item.get("selector") or item.get("id") or "")
        if not selector:
            continue
        if item.get("reused") is True:
            cross_hit = _owner._is_cross_class_runtime_claim(item)
            if cross_hit is not None:
                pending_conflicts.append(_owner._make_diag(
                    _owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, item.get("id") or selector,
                    "runtime shared test reuse evidence only (cross-class proof forbidden)",
                    cross_hit, rel, original_locator=_owner._locator(rel, sha), explicit_category="conflict",
                ))
                pending_runtime_reuse.append({
                    "reuse_class": "runtime_build_and_test_reuse",
                    "run_id": run_id,
                    "receipt_locator": _owner._locator(rel, sha),
                    "reused_from_run_id": item.get("reused_from_run_id") or item.get("source_run_id"),
                    "kind": "shared_test_evidence",
                    "test_id": item.get("id"),
                    "original_executed_at": item.get("original_executed_at"),
                    "decision": "rejected",
                    "reason": f"cross_class_reuse_forbidden:{cross_hit}",
                })
                continue
            orig_ts = item.get("original_executed_at")
            if type(orig_ts) is not str or not orig_ts.strip():
                pending_conflicts.append(_owner._make_diag(
                    _owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, item.get("id") or selector,
                    "nonempty preserved original_executed_at on reused runtime test evidence",
                    orig_ts, rel, original_locator=_owner._locator(rel, sha), explicit_category="conflict",
                ))
                agg.original_timestamps_preserved = False
            elif orig_ts.strip() in run_timestamps and item.get("reused_from_run_id") != run_id:
                pending_conflicts.append(_owner._make_diag(
                    _owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, item.get("id") or selector,
                    "preserved original_executed_at from source run (must not refresh to reusing run timestamp)",
                    {"original_executed_at": orig_ts, "run_timestamps": sorted(run_timestamps)},
                    rel, original_locator=_owner._locator(rel, sha), explicit_category="conflict",
                ))
                agg.original_timestamps_preserved = False
            pending_tests.append((snapshot_digest, selector, True))
            rec = {
                "reuse_class": "runtime_build_and_test_reuse",
                "run_id": run_id,
                "receipt_locator": _owner._locator(rel, sha),
                "reused_from_run_id": item.get("reused_from_run_id") or item.get("source_run_id"),
                "kind": "shared_test_evidence",
                "test_id": item.get("id"),
                "original_executed_at": orig_ts,
                "decision": "reused",
                "reason": item.get("reuse_reason") or "same_snapshot_shared_test_deduplicated",
            }
            pending_runtime_reuse.append(rec)
            reuse_refs.append({"reuse_class": "runtime_build_and_test_reuse", "kind": "shared_test_evidence", "test_id": item.get("id"), "original_executed_at": orig_ts})
        else:
            pending_tests.append((snapshot_digest, selector, False))


def _read_rejected_runtime_reuse(_owner, data, run_id, rel, sha, pending_runtime_reuse):
    for rej in data.get("reuse_rejections", []) if isinstance(data.get("reuse_rejections"), list) else []:
        if not isinstance(rej, dict):
            continue
        pending_runtime_reuse.append({
            "reuse_class": "runtime_build_and_test_reuse",
            "run_id": run_id,
            "receipt_locator": _owner._locator(rel, sha),
            "reused_from_run_id": rej.get("reused_from_run_id") or rej.get("source_run_id"),
            "kind": rej.get("kind") or "shared_test_evidence",
            "test_id": rej.get("test_id") or rej.get("id"),
            "original_executed_at": rej.get("original_executed_at"),
            "decision": "rejected",
            "reason": rej.get("reason") or rej.get("reason_code") or "reuse_rejected",
        })


def _is_cross_class_runtime_claim(_owner, item: dict[str, Any]) -> str | None:
    """Detect attempts to supply Story 2.9 planning adoption or apply journals as runtime build/test reuse."""
    for key in ("reuse_class", "source_class", "source_kind", "evidence_source", "reused_from", "reused_from_path", "source_locator", "reused_from_run_id"):
        val = item.get(key)
        if isinstance(val, str):
            low = val.strip().lower()
            for marker in _owner._CROSS_CLASS_PLANNING_SOURCES:
                if marker in low:
                    return f"{key}={val}"
        elif isinstance(val, dict):
            p = str(val.get("path") or "").lower()
            for marker in _owner._CROSS_CLASS_PLANNING_SOURCES:
                if marker in p:
                    return f"{key}.path={val.get('path')}"
    return None


def _ingest_coverage_receipt(_owner, agg: _Aggregator, path: Path) -> None:
    """Ingest Story 4.3/4.4 coverage-receipt.json (build/prewarm, shared test reuse, stop_loss, quality floor)."""
    rel_check = _owner._rel_posix(agg.root, path)
    if rel_check in agg._seen_receipt_paths:
        return
    data, sha, rel = _owner._read_strict_json(agg, path)
    if data is None:
        return
    run_id = str(data.get("run_id") or path.parent.name)
    scope_id = data.get("scope_id") if isinstance(data.get("scope_id"), str) else None
    flow_id = data.get("flow_id") if isinstance(data.get("flow_id"), str) else None
    snapshot_digest = str(data.get("snapshot_digest") or "unknown")

    if not agg.matches_filters(
        operation_or_run_id=run_id,
        scope_or_flow_id=flow_id or scope_id,
        stage="flow_verify",
        task_id=data.get("task_id"),
    ):
        # Also allow scope_id match when flow_id is distinct and filter_scope_id was requested.
        if not (agg.filter_scope_id and scope_id == agg.filter_scope_id and agg.matches_filters(
            operation_or_run_id=run_id, scope_or_flow_id=scope_id, stage="flow_verify", task_id=data.get("task_id")
        )):
            return

    agg._seen_receipt_paths.add(rel)

    metrics = data.get("metrics") if isinstance(data.get("metrics"), dict) else {}
    obs_disp = _owner._positive_or_zero_int(metrics.get("observed_dispatches")) or 0
    res_disp = _owner._positive_or_zero_int(metrics.get("reserved_dispatches"))

    # Pre-compute local build/prewarm & reuse lists, then commit ONLY if add_event returns True!
    bp_local = {
        "dotnet_build_executed": 0,
        "dotnet_build_reused": 0,
        "godot_prewarm_executed": 0,
        "godot_prewarm_reused": 0,
    }
    reuse_refs: list[dict[str, Any]] = []
    pending_runtime_reuse: list[dict[str, Any]] = []
    pending_conflicts: list[dict[str, Any]] = []
    pending_tests: list[tuple[str, str, bool]] = []

    run_timestamps: set[str] = {
        str(data[k]).strip()
        for k in ("finished_at", "generated_at", "completed_at", "executed_at")
        if isinstance(data.get(k), str) and data[k].strip()
    }

    _read_runtime_build_reuse(_owner,
        agg, data, run_id, rel, sha, run_timestamps, bp_local, pending_conflicts, pending_runtime_reuse, reuse_refs,
    )
    _read_runtime_test_reuse(_owner,
        agg, data, run_id, rel, sha, snapshot_digest, run_timestamps, pending_conflicts, pending_tests, pending_runtime_reuse, reuse_refs,
    )
    _read_rejected_runtime_reuse(_owner, data, run_id, rel, sha, pending_runtime_reuse)
    newly_added = _coverage_commit._record_coverage_receipt_event(_owner,
        agg, data, run_id, scope_id, flow_id, rel, sha, obs_disp, bp_local, reuse_refs,
    )
    if not newly_added:
        return

    _coverage_commit._commit_coverage_receipt_observations(_owner,
        agg, data, run_id, scope_id, rel, sha, pending_conflicts, pending_runtime_reuse,
        bp_local, pending_tests, res_disp, obs_disp,
    )
