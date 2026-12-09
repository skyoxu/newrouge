"""Planning page page action entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_planning_page_page_chapter6_routing as _page_chapter6_routing
import _b_route_planning_page_page_inspection_routing as _page_inspection_routing


def execute_planning_page_action(
    _owner, root: Path, request: dict[str, Any], *, command_runner: CommandRunner | None,
    timeout: int, events_log: str | None,
) -> dict[str, Any]:
    """Validate and delegate one page action to its real owning entrypoint."""
    started_mono = _owner.time.monotonic()
    try:
        root_path = _owner._validate_root(root)
    except _owner.codec.CodecError as err:
        return _owner._finish(None, _owner._blocked({}, [err.diagnostic.to_dict()], status="invalid_arguments"),
                       recommendation_only=True, before=None, root=None)
    events_target: tuple[Path, str] | None = None
    if events_log is not None:
        try:
            events_target = _owner._validate_events_log_path(root_path, events_log)
        except _owner.codec.CodecError as err:
            return _owner._finish(None, _owner._blocked({}, [err.diagnostic.to_dict()], status="invalid_arguments"),
                           recommendation_only=True, before=None, root=None)
    try:
        clean = _owner.validate_request(root_path, request)
    except _owner.codec.CodecError as err:
        action = request.get("action") if isinstance(request, dict) and type(request.get("action")) is str else None
        return _owner._emit_page_stage_event(
            events_target, {"action": action},
            _owner._finish({"action": action}, _owner._blocked({}, [err.diagnostic.to_dict()], status="invalid_arguments"),
                    recommendation_only=True, before=None, root=None),
            started_mono,
        )
    read_only = _owner._read_only(clean)
    if clean.get("recommendation_only") is False and clean["action"] == "inspect":
        return _owner._finish(clean, _owner._blocked(clean, [_owner._diag(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.CONTENT,
                                                     "recommendation_only", True, False)],
                                       status="invalid_arguments"),
                       recommendation_only=True, before=None, root=None)
    if clean.get("recommendation_only") is True and not read_only:
        return _owner._finish(clean, _owner._blocked(clean, [_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT,
                                                     "recommendation_only",
                                                     "read-only stage for recommendation_only requests",
                                                     {"action": clean["action"], "stage": clean.get("stage")})],
                                       status="invalid_arguments"),
                       recommendation_only=True, before=None, root=None)
    before = _owner.snapshot_pointers(root_path)
    try:
        if clean["action"] == "inspect":
            result = _page_inspection_routing._route_page_inspection(_owner, root_path, clean, command_runner, timeout)
            return _owner._emit_page_stage_event(
                events_target, clean,
                _owner._finish(clean, result, recommendation_only=True, before=before, root=root_path),
                started_mono,
            )
        if clean["action"] == "chapter6":
            result = _page_chapter6_routing._route_page_chapter6_action(_owner, root_path, clean, read_only)
            return _owner._emit_page_stage_event(
                events_target, clean,
                _owner._finish(clean, result, recommendation_only=read_only, before=before, root=root_path),
                started_mono,
            )
        argv, info = _owner._build_delegate(root_path, clean)
        result = info if argv is None else _owner._run_delegate(root_path, clean, argv, info, command_runner, timeout)
        return _owner._emit_page_stage_event(
            events_target, clean,
            _owner._finish(clean, result, recommendation_only=read_only, before=before, root=root_path),
            started_mono,
        )
    except _owner.codec.CodecError as err:
        return _owner._emit_page_stage_event(
            events_target, clean,
            _owner._finish(clean, _owner._blocked(clean, [err.diagnostic.to_dict()], status="invalid_arguments"),
                    recommendation_only=read_only, before=before, root=root_path),
            started_mono,
        )
