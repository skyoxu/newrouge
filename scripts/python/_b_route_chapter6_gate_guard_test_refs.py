"""Chapter6 gate guard test refs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _inspect_test_refs_mutation_origin(_owner, root_path, tid, presence):
    if (
        presence["has_b_traces"]
        or presence["capability_apply_pending"]
        or presence["pending_journals"]
        or presence["na_labels"]
    ):
        origin = _owner.task_resolver.resolve_task_origin(root_path, tid)
        route = str(origin.get("route") or "blocked")
        if route in ("B", "A", "blocked") or not origin.get("ok") or not origin.get("stable"):
            expected_msg = (
                "governed Story 1.5/3C update for frozen-A task test_refs (no Chapter 6 mutation)"
                if route == "A"
                else "governed 3C/Chapter 4-5 update for B-route task test_refs (no Chapter 6 mutation)"
            )
            d = _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(tid),
                expected=expected_msg,
                actual={"route": route, "changed": True, "return_stage": "3C"},
                resume_ref=_owner.task_resolver.TRIPLET["back"],
            )
            return {
                "ok": False,
                "allow_write": False,
                "changed": True,
                "task_id": tid,
                "route": route,
                "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
                "return_stage": "3C",
                "message": (
                    "frozen_a_test_refs_mutation_blocked_in_chapter6"
                    if route == "A"
                    else "b_route_test_refs_mutation_blocked_in_chapter6"
                ),
                "diagnostics": [d],
                **_owner.INVARIANT_FLAGS,
            }
    return None


def guard_task_test_refs_sync(
    _owner, root: Path | str, task_id: Any, *, changed: bool,
) -> dict[str, Any]:
    """Guard test_refs sync helpers: zero write if unchanged; block B-route and frozen-A mutation."""
    try:
        root_path = _owner.task_resolver._validate_root(Path(root))
        tid = _owner.parse_strict_task_id(task_id)
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        return {
            "ok": False,
            "allow_write": False,
            "changed": bool(changed),
            "task_id": None,
            "route": "blocked",
            "reason_code": d["reason_code"],
            "return_stage": _owner._extract_return_stage_from_diag(d, default="5"),
            "message": f"invalid_arguments:{d['reason_code']}",
            "diagnostics": [d],
            **_owner.INVARIANT_FLAGS,
        }
    if not changed:
        return {
            "ok": True,
            "allow_write": False,
            "changed": False,
            "task_id": tid,
            "reason_code": _owner.codec.ReasonCode.OK.value,
            "return_stage": None,
            "message": "unchanged_zero_write",
            "diagnostics": [],
            **_owner.INVARIANT_FLAGS,
        }

    presence = _owner.detect_b_route_presence(root_path, tid)
    blocked = _inspect_test_refs_mutation_origin(_owner, root_path, tid, presence)
    if blocked is not None:
        return blocked

    return {
        "ok": True,
        "allow_write": True,
        "changed": True,
        "task_id": tid,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "return_stage": None,
        "message": "write_allowed",
        "diagnostics": [],
        **_owner.INVARIANT_FLAGS,
    }
