"""Planning page resume input authority."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _planner_resume_check(_owner, root: Path, family: str, run_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    registry_value, registry_problem = _owner._registry(root)
    archived_tids = _owner._archived_clear_transactions(root)
    reopen_markers = _owner._load_reopen_markers(root)
    rel = f"logs/ci/{family}/{run_id}/run.json"
    safe = _owner._safe_path(root, rel)
    if safe is None:
        return _owner._diag(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, run_id,
                     "canonical non-reparse planner run.json path", rel, rel), None
    if not safe.is_file():
        return _owner._diag(_owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.REFERENCE, run_id,
                     "existing planner run.json for resume", None, rel), None
    state, read_problem = _owner._read_json(root, rel)
    if read_problem is not None:
        return read_problem, None
    if not isinstance(state, dict):
        return _owner._diag(_owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.SCHEMA, run_id, "run.json object", None, rel), None
    record = _owner._run_record(root, family, run_id, registry_value, registry_problem,
                         archived_tids=archived_tids, reopen_markers=reopen_markers)
    if record is None:
        return _owner._diag(_owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.SCHEMA, run_id, "run.json object", None, rel), None
    if record.get("status") == "corrupt" or record.get("revoked") or record.get("budget_exhausted"):
        return record["diagnostic"], None
    if not record.get("recoverable"):
        return _owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, run_id, "nonterminal recoverable planner run",
                     {"phase": record.get("phase"), "selection_status": record.get("selection_status"),
                      "terminal": record.get("terminal")}, rel), None
    return None, state


def _hydrate_resume_bindings(_owner, root: Path, family: str, run_id: str, clean: dict[str, Any], state: dict[str, Any]) -> tuple[str | None, str | None, dict[str, Any] | None]:
    rel = f"logs/ci/{family}/{run_id}/run.json"
    runtime = state.get("planning_runtime") if isinstance(state.get("planning_runtime"), dict) else {}
    stored_prepared = (state.get("prepared_ref") if type(state.get("prepared_ref")) is str and state.get("prepared_ref")
                       else runtime.get("prepared_ref") if type(runtime.get("prepared_ref")) is str and runtime.get("prepared_ref")
                       else None)
    stored_profile = (state.get("planning_profile") if type(state.get("planning_profile")) is str and state.get("planning_profile")
                      else runtime.get("profile") if type(runtime.get("profile")) is str and runtime.get("profile")
                      else runtime.get("planning_profile") if type(runtime.get("planning_profile")) is str and runtime.get("planning_profile")
                      else None)
    if clean.get("prepared_ref") and stored_prepared and clean["prepared_ref"] != stored_prepared:
        return None, None, _owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, run_id,
                                 stored_prepared, clean["prepared_ref"], rel)
    if clean.get("planning_profile") and stored_profile and clean["planning_profile"] != stored_profile:
        return None, None, _owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, run_id,
                                 stored_profile, clean["planning_profile"], rel)
    prepared_ref = clean.get("prepared_ref") or stored_prepared
    if prepared_ref is not None and not clean.get("prepared_ref"):
        prepared_ref = _owner._validated_path(root, "prepared_ref", prepared_ref)
    planning_profile = clean.get("planning_profile") or stored_profile
    return prepared_ref, planning_profile, None
