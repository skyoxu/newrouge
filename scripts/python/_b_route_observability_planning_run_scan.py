"""Observability planning run scan."""

from __future__ import annotations

from typing import Any
import _b_route_observability_planning_dispatch_emit as _planning_dispatch_emit
import _b_route_observability_planning_dispatch_match as _planning_dispatch_match
import _b_route_observability_planning_input_scan as _planning_input_scan
import _b_route_observability_planning_reservations as _planning_reservations
import _b_route_observability_planning_run_reuse as _planning_run_reuse
import _b_route_observability_planning_worker_receipts as _planning_worker_receipts


def _observe_planning_run_families(_owner, agg, ci_root):
    for family in ("capability-planning", "mvg-planning"):
        fam_root = ci_root / family
        if agg.filter_run_id and _owner._is_safe_fs_segment(agg.filter_run_id):
            cand = fam_root / agg.filter_run_id
            try:
                _owner._check_ancestors_no_reparse(agg.root, cand)
                run_dirs = [cand] if _owner.os.path.lexists(cand) else []
            except ValueError as exc:
                rel = _owner._rel_posix(agg.root, cand)
                agg.add_diagnostic(_owner._make_diag(
                    _owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, rel,
                    "directory without symlink or reparse point", str(exc)[:200], rel,
                    original_locator=_owner._locator(rel, None),
                ))
                run_dirs = []
        else:
            run_dirs = _owner._safe_children(fam_root, agg, dirs_only=True, limit=_owner.MAX_PLANNER_RUN_DIRS, sort_by_mtime_desc=True)

        for rdir in run_dirs:
            _observe_planning_run(_owner, agg, family, rdir)


def _observe_planning_run(_owner, agg, family, rdir):
    if rdir.name in ("recovery", "clears"):
        return
    run_json_path = rdir / "run.json"
    run_data, run_sha, run_rel = (None, None, _owner._rel_posix(agg.root, run_json_path))
    if _owner.os.path.lexists(run_json_path):
        run_data, run_sha, run_rel = _owner._read_strict_json(agg, run_json_path)

    run_id = str((run_data or {}).get("run_id") or rdir.name)
    scope_id = (run_data or {}).get("scope_id") if isinstance((run_data or {}).get("scope_id"), str) else None
    if not agg.matches_filters(operation_or_run_id=run_id, scope_or_flow_id=scope_id, stage="3B"):
        return

    # Alias map unifies coordinator reservation_id, canonical request_identity, dispatch_id, and dispatch-<n> into 1 key.
    alias_to_canon: dict[str, str] = {}
    reservations_by_key: dict[str, dict[str, Any]] = {}
    worker_proj_by_key: dict[str, list[str]] = {}
    receipts_by_key: dict[str, tuple[dict[str, Any], str | None, str]] = {}

    def _resolve_or_register_key(
        *,
        reservation_id: Any = None,
        request_identity: Any = None,
        dispatch_id: Any = None,
        number: Any = None,
        fallback: str | None = None,
    ) -> str | None:
        aliases: list[str] = []
        res_s = reservation_id.strip() if isinstance(reservation_id, str) and reservation_id.strip() else None
        req_s = _owner._normalize_request_identity(request_identity)
        did_s = dispatch_id.strip() if isinstance(dispatch_id, str) and dispatch_id.strip() else None
        num_i = _owner._positive_or_zero_int(number)
        num_s = f"dispatch-{num_i}" if num_i is not None else None
        for a in (res_s, req_s, did_s, num_s):
            if a:
                aliases.append(a)
        if not aliases and fallback:
            aliases.append(fallback)
        if not aliases:
            return None
        for a in aliases:
            if a in alias_to_canon:
                canon = alias_to_canon[a]
                for b in aliases:
                    alias_to_canon.setdefault(b, canon)
                return canon
        canon = aliases[0]
        for a in aliases:
            alias_to_canon[a] = canon
        return canon
    reserved_budget_ceiling, logical_reserved_count = _planning_reservations._observe_run_reservations(_owner,
        agg, run_data, run_rel, run_sha, run_id, _resolve_or_register_key, reservations_by_key,
    )
    _planning_worker_receipts._observe_run_worker_projections(_owner, agg, rdir, _resolve_or_register_key, worker_proj_by_key)
    _planning_worker_receipts._observe_run_dispatch_receipts(_owner, agg, rdir, _resolve_or_register_key, receipts_by_key)
    run_actual_dispatches, run_reserved_only, run_has_measured = _planning_dispatch_match._count_run_observed_dispatches(_owner,
        agg, family, run_id, scope_id, run_data, run_rel, run_sha, reservations_by_key, worker_proj_by_key, receipts_by_key,
    )
    _planning_dispatch_emit._record_planning_run_summary(_owner,
        agg, family, run_id, scope_id, run_data, run_rel, run_sha, logical_reserved_count,
        reserved_budget_ceiling, run_actual_dispatches, run_reserved_only, run_has_measured,
        receipts_by_key, reservations_by_key,
    )
    _planning_run_reuse._observe_planning_run_reuse(_owner, agg, rdir, run_id)


def _scan_3b_planning_runs(_owner, agg: _Aggregator) -> None:
    """Bounded 1-level scan of 3B planning runs; NEVER rglob over mvg/capability-planning!"""
    ci_root = agg.root / "logs" / "ci"

    _planning_input_scan._observe_planning_input_evidence(_owner, agg, ci_root)

    # 2. capability-planning/<run_id> and mvg-planning/<run_id> (bounded newest N=50)
    _observe_planning_run_families(_owner, agg, ci_root)
    _planning_run_reuse._observe_planning_recovery_registries(_owner, agg)
