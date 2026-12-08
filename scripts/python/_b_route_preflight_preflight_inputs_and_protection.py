"""Preflight inputs and protection."""

from __future__ import annotations

def _observe_preflight_candidate_and_protection(
    _owner, observations, result, epics, protection_input, candidate_path,
):
    observations.read(_owner.path(epics))
    value, snapshot, report = _owner._load_protection(observations, _owner.path(protection_input), epics, result["diagnostics"])
    candidate, sources = _owner._carrier(observations, _owner.path(candidate_path))
    result["protection_validation"] = {"archive_integrity_verified": True,
        "capture_complete": snapshot["capture_complete"],
        "lawful_absences": ["no cumulative Task manifest in a verified original zero-Task repository"]
            if not snapshot["tasks"] and not snapshot["cumulative"] else []}
    result["candidate_sources"] = sources
    return candidate, value, snapshot


def _compare_preflight_candidate_views(_owner, observations, candidate, result, snapshot):
    changes, diagnostics, before_docs, after_docs = _owner._changes(observations, candidate)
    result["changes"] = changes
    result["diagnostics"].extend(diagnostics)
    zero_task_manifest_absence = not snapshot["tasks"] and not snapshot["cumulative"]
    return zero_task_manifest_absence, changes, before_docs, after_docs
