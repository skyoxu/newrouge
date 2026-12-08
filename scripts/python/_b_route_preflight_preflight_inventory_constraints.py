"""Preflight inventory constraints."""

from __future__ import annotations

def _observe_current_preflight_inventory(_owner, observations, zero_task_manifest_absence, result, epics):
    current_inventory, summary, diagnostics = _owner._current_inventory(observations, epics,
        zero_task_manifest_absence=zero_task_manifest_absence)
    result["current_inventory"] = summary
    result["diagnostics"].extend(diagnostics)
    return current_inventory


def _observe_candidate_preflight_inventory(
    _owner, observations, current_inventory, candidate, zero_task_manifest_absence, result, epics,
):
    candidate_inventory, diagnostics = _owner._candidate_inventory(observations, epics, candidate, current_inventory,
        zero_task_manifest_absence=zero_task_manifest_absence)
    result["candidate_inventory"] = candidate_inventory
    result["diagnostics"].extend(diagnostics)
    return candidate_inventory
