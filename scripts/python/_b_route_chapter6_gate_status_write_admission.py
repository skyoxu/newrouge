"""Chapter6 gate status write admission."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_requested_status_views(_owner, sync_views, target_views, tid, to_status):
    selected_views: tuple[str, ...] = ()
    if sync_views:
        if isinstance(target_views, (str, bytes)):
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_ARGUMENT,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=str(tid),
                expected="nonempty subset of ('back', 'gameplay')",
                actual=target_views,
            )
        selected_views = tuple(dict.fromkeys(str(v) for v in target_views))
        if not selected_views or any(v not in ("back", "gameplay") for v in selected_views):
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_ARGUMENT,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=str(tid),
                expected="nonempty subset of ('back', 'gameplay')",
                actual=target_views,
            )
        if to_status not in _owner.inventory.VIEW_STATES:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_ENUM,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=str(tid),
                expected=sorted(_owner.inventory.VIEW_STATES),
                actual=to_status,
            )
    return selected_views


def _verify_status_write_route(_owner, root_path, tid, presence):
    if presence["has_b_traces"]:
        origin = _owner.task_resolver.resolve_task_origin(root_path, tid, operation="run-single-task-chapter6")
        origin_fab = origin.get("frozen_a_boundary") or {}
        origin_diags = list(origin.get("diagnostics") or [])
        origin_a_write_allowed = origin_fab.get("a_write_allowed", True)
        if any(
            isinstance(d, dict) and isinstance(d.get("actual"), dict) and d["actual"].get("a_write_allowed") is False
            for d in origin_diags
        ):
            origin_a_write_allowed = False
        if (
            origin.get("route") == "blocked"
            or not origin.get("ok")
            or not origin.get("stable")
            or (origin.get("route") == "A" and not origin_a_write_allowed)
        ):
            resume_ref = origin_diags[0].get("resume_ref") if origin_diags and isinstance(origin_diags[0], dict) else _owner.task_resolver.ORIGINS_PATH
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(tid),
                expected="unblocked task origin with write permission before status write",
                actual={
                    "route": origin.get("route"),
                    "ok": origin.get("ok"),
                    "a_write_allowed": origin_a_write_allowed,
                    "route_required": origin.get("route_required"),
                    "return_stage": "3C",
                },
                resume_ref=resume_ref,
            )


def validate_taskmaster_status_write_guard(
    _owner, root: Path | str, task_id: Any, to_status: str, *, sync_views: bool,
    target_views: tuple[str, ...] | list[str],
) -> tuple[Path, int, tuple[str, ...], tuple[str, ...]]:
    """Validate status enum, view subset, B-route presence/origin, and pending markers before writing."""
    root_path = _owner.task_resolver._validate_root(Path(root))
    tid = _owner.parse_strict_task_id(task_id)
    if type(to_status) is not str or to_status not in _owner.inventory.MASTER_STATES:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ENUM,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=str(tid),
            expected=sorted(_owner.inventory.MASTER_STATES),
            actual=to_status,
        )

    selected_views = _validate_requested_status_views(_owner, sync_views, target_views, tid, to_status)

    presence = _owner.detect_b_route_presence(root_path, tid)
    if (
        presence["capability_apply_pending"]
        or presence["pending_journals"]
        or presence["na_labels"]
    ):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(tid),
            expected="zero pending apply markers, journals, or non-authoritative N/A labels before status write",
            actual={
                "capability_apply_pending": presence["capability_apply_pending"],
                "pending_journals": presence["pending_journals"],
                "na_labels": presence["na_labels"],
                "return_stage": "5",
            },
            resume_ref=_owner.op_scope.CAP_PENDING if presence["capability_apply_pending"] else _owner.task_resolver.TRIPLET["master"],
        )
    _verify_status_write_route(_owner, root_path, tid, presence)

    master_rel = _owner.task_resolver.TRIPLET["master"]
    target_paths = [master_rel] + [_owner.task_resolver.TRIPLET[v] for v in selected_views]
    scopes = _owner.op_scope.resource_scopes(target_paths=target_paths, task_ids=[tid])
    return root_path, tid, selected_views, scopes
