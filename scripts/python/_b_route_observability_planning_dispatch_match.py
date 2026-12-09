"""Observability planning dispatch match."""

from __future__ import annotations

from typing import Any
import _b_route_observability_planning_dispatch_emit as _planning_dispatch_emit


def _correlate_dispatch_documents(
    _owner,
    dkey,
    run_data,
    run_rel,
    run_sha,
    reservations_by_key,
    worker_proj_by_key,
    receipts_by_key,
):
    res_row = reservations_by_key.get(dkey)
    proj_rels = worker_proj_by_key.get(dkey, [])
    rec_tuple = receipts_by_key.get(dkey)
    sources: list[str] = []
    if res_row is not None and run_data is not None:
        sources.append(run_rel)
    for prel in proj_rels:
        if prel not in sources:
            sources.append(prel)

    dispatched = False
    eff_payload: dict[str, Any] | None = None
    eff_sha: str | None = run_sha
    eff_rel: str = run_rel

    if rec_tuple is not None:
        rdata, rsha, rrel = rec_tuple
        sources.append(rrel)
        eff_payload, eff_sha, eff_rel = rdata, rsha, rrel
        dispatched = _owner._is_receipt_dispatched(rdata)
    elif res_row is not None:
        outcome = res_row.get("outcome")
        row_status = str(res_row.get("status") or "").strip().lower()
        if isinstance(outcome, dict) and outcome and str(outcome.get("status") or "").strip().lower() != "reserved":
            dispatched = True
            eff_payload = {**res_row, **outcome}
        elif row_status not in ("", "reserved"):
            dispatched = True
            eff_payload = res_row
    return sources, dispatched, eff_payload, eff_sha, eff_rel


def _count_run_observed_dispatches(
    _owner,
    agg,
    family,
    run_id,
    scope_id,
    run_data,
    run_rel,
    run_sha,
    reservations_by_key,
    worker_proj_by_key,
    receipts_by_key,
):
    all_keys = sorted(set(reservations_by_key) | set(worker_proj_by_key) | set(receipts_by_key))
    run_actual_dispatches = 0
    run_reserved_only = 0
    run_has_measured = False

    for dkey in all_keys:
        dedup_tuple = (run_id, dkey)
        if dedup_tuple in agg._seen_dispatch_keys:
            continue
        agg._seen_dispatch_keys.add(dedup_tuple)
        sources, dispatched, eff_payload, eff_sha, eff_rel = _correlate_dispatch_documents(_owner,
            dkey, run_data, run_rel, run_sha, reservations_by_key, worker_proj_by_key, receipts_by_key,
        )
        if dispatched and eff_payload is not None:
            matched_count, matched_measured = _planning_dispatch_emit._record_measured_planning_dispatch(_owner,
                agg, family, run_id, scope_id, dkey, sources, eff_payload, eff_sha, eff_rel,
            )
            run_actual_dispatches += matched_count
            run_has_measured = run_has_measured or matched_measured
        else:
            # Reservation, worker projection, or status=="reserved" stub without an actual execution outcome.
            run_reserved_only += 1
            agg.reserved_only_not_dispatched += 1
            agg.correlated_dispatches.append({
                "run_id": run_id,
                "dispatch_key": dkey,
                "counted_as": 0,
                "dispatched": False,
                "reserved_only": True,
                "correlated_sources": sources,
                "original_locator": _owner._locator(eff_rel, eff_sha),
            })
    return run_actual_dispatches, run_reserved_only, run_has_measured
