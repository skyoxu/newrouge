"""Planning page delegate invocation."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_planning_page_planner_action_arguments as _planner_action_arguments
import _b_route_planning_page_source_action_arguments as _source_action_arguments
import _b_route_planning_page_task_action_arguments as _task_action_arguments


def _build_delegate(_owner, root: Path, clean: dict[str, Any]) -> tuple[list[str] | None, dict[str, Any]]:
    """Return (argv, info) for subprocess delegates, or (None, blocked-result) when gated."""
    action = clean["action"]
    stage = clean.get("stage")
    info: dict[str, Any] = {}
    if action == "3a_sources":
        return _source_action_arguments._build_source_stage_delegate(_owner, root, clean, stage, info)
    if action in _owner.FAMILY_FOR_ACTION:
        return _planner_action_arguments._build_planner_family_delegate(_owner, root, clean, stage, info, action)
    if action == "3b_adoption":
        if stage not in _owner.ADOPTION_STAGES:
            raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "stage", list(_owner.ADOPTION_STAGES), stage)
        _owner._require(clean, "operation_id")
        argv = _owner._python("b_route_adoption.py") + ["--root", str(root), "--stage", stage,
                                                 "--operation-id", clean["operation_id"]]
        if stage == "inspect":
            argv.append("--context")
        if stage == "prepare" and clean.get("request_ref"):
            argv += ["--request", clean["request_ref"]]
        info.update(stage=stage, operation_id=clean["operation_id"], cli="dev_cli.py b-route-adoption")
        return argv, info
    if action in ("3c_task_preview", "3c_task_compile"):
        return _task_action_arguments._build_page_task_stage_delegate(_owner, root, clean, stage, info, action)
    raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "action", list(_owner.ACTIONS), action)
