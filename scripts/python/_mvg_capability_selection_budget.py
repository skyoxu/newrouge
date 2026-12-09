"""Resolve coordinator time, invocation and stage budgets."""

from __future__ import annotations

def resolve_3b_max_workers(m, explicit: int | None = None) -> int:
    """Resolve bounded worker concurrency (1..8), defaulting to 1 when unset."""
    if explicit is not None:
        if type(explicit) is not int or explicit < 1 or explicit > 8:
            raise ValueError("invalid_max_workers")
        return explicit
    raw = m.os.environ.get("NEWROGUE_3B_MAX_WORKERS", "").strip()
    if not raw:
        return 1
    if not (raw.isascii() and raw.isdigit()):
        raise ValueError("invalid_max_workers")
    value = int(raw)
    if value < 1 or value > 8:
        raise ValueError("invalid_max_workers")
    return value


def _selector_recovery_active(m, state):
    epoch = state.get("b_route_execution_transition") or {}
    if state.get("b_route_selector_recovery") or epoch.get("schema_version") == "newrouge.b-route-selector-source-epoch.v1":
        from _b_route_selector_recovery import is_selector_recovery
        return is_selector_recovery(state)
    return False


def _monotonic(m):
    return m.time.monotonic()


def remaining_time(m, state, label=None):
    """Adapt only Capability's original active-time pools; MVG has none."""
    from _b_route_planning_runtime import descriptor
    desc = descriptor(state)
    if desc["planner"] != "capabilities":
        return None
    calls = state.get("capability_selection", {}).get("calls", [])
    def activity(rows):
        import math
        total = 0
        for row in rows:
            elapsed = (row.get("outcome") or {}).get("active_elapsed_seconds")
            if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
                elapsed = row.get("request_identity", {}).get("timeout_sec", 0)
            total += elapsed
        return total
    limits = desc["limits"]
    remaining = limits["total_budget_sec"] - activity(calls)
    if label is not None:
        info = state.get("runner_configuration", {}).get("backend_info", {})
        allowance = limits["candidate_budget_sec"] + (limits["synthesis_budget_sec"]
            if info.get("supports_synthesis_budget") is True else 0)
        remaining = min(remaining, allowance - activity([row for row in calls if row.get("candidate") == label]))
    return remaining


def funded_timeout(m, state, label, request, *, deadline_remaining=None):
    """Fund the actual invocation before reserving it; never round time up."""
    from _b_route_planning_runtime import descriptor
    desc = descriptor(state)
    requested = request["requested_timeout_sec"]
    if desc["planner"] == "capabilities" and request.get("synthesis"):
        info = state.get("runner_configuration", {}).get("backend_info", {})
        if info.get("supports_synthesis_budget") is True:
            requested = desc["limits"]["synthesis_budget_sec"]
    bounds = [requested]
    remaining = m.remaining_time(state, label)
    if remaining is not None:
        bounds.append(remaining)
    if deadline_remaining is not None:
        bounds.append(deadline_remaining)
    funded = int(min(bounds))
    if funded < 1:
        raise m.RunBudgetExhausted("b_route_active_time_cannot_fund_invocation")
    return funded


def campaign_preflight(m, state, used):
    """Retain prior liabilities and a complete successor before every reserve."""
    funding = state.get("b_route_campaign_funding")
    if funding is None:
        return
    if (set(funding) != {"schema_version", "paid_or_unknown_before_run", "campaign_limit", "subsequent_full_reservation", "maximum_native_charges", "released"}
            or funding["schema_version"] != "newrouge.story25-native-funding.v1"
            or any(type(funding[key]) is not int for key in funding if key != "schema_version")
            or funding["campaign_limit"] != 290 or funding["released"] != 0
            or funding["paid_or_unknown_before_run"] < 55 or funding["subsequent_full_reservation"] < 0
            or funding["maximum_native_charges"] != funding["campaign_limit"] - funding["paid_or_unknown_before_run"] - funding["subsequent_full_reservation"]):
        raise ValueError("b_route_campaign_funding_changed")
    if used >= funding["maximum_native_charges"]:
        raise m.RunBudgetExhausted("b_route_campaign_cannot_fund_complete_successor")


def scope_cost_budget(m, phase, *, remaining_run, remaining_lineage, remaining_candidates,
                      known_evidence_calls, future_scopes):
    """Only the current accepted base can establish a hard call lower bound."""
    own_review = 1 if phase == "inspect" else 0
    return {"remaining": {"run": remaining_run, "lineage": remaining_lineage},
        "future": {"run": own_review + (2 + known_evidence_calls) * remaining_candidates,
            "lineage": own_review}, "selector_calls": 1,
        "unknown_future_scope_estimate": {"run": 7 * future_scopes, "lineage": 2 * future_scopes}}


def selector_cost_preflight(m, path, *, remaining_run, lineage_invocations, future_scopes, state=None):
    """Future bases may permit zero-call adoption; recheck on entering each scope."""
    import plan_mvg as pm
    from _mvg_capability_generation import stage_cost_preflight
    if set(lineage_invocations) != set(m.candidate_labels(state) if state is not None else pm.MVG_CANDIDATE_LABELS):
        raise ValueError("mvg_selector_lineage_budget_missing")
    return stage_cost_preflight(path, phase="selection", evidence_calls=0,
        remaining={"run": remaining_run,
            "lineage": min(pm.MVG_CANDIDATE_INVOCATION_LIMIT - count for count in lineage_invocations.values())},
        future={"run": 0, "lineage": 0}, selector_calls=0,
        unknown_future_scope_estimate={"run": 7 * future_scopes, "lineage": 2 * future_scopes})
