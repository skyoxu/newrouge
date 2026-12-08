"""Task resolver task origin entry."""

from __future__ import annotations

from _b_route_task_resolver_task_origin_state import TaskOriginObservation
from pathlib import Path
from typing import Any
from typing import Callable
import _b_route_task_resolver_task_origin_entry_inputs as _task_origin_entry_inputs
import _b_route_task_resolver_task_origin_governance as _task_origin_governance
import _b_route_task_resolver_task_origin_reread as _task_origin_reread


def resolve_task_origin(
    _owner, root: Path | str, task_id: Any, *, operation: str | None,
    before_reread: Callable[[], None] | None,
) -> dict[str, Any]:
    """Pure read-only zero-write Task origin and applicable plan-set resolver."""
    state = TaskOriginObservation(root, task_id, operation)
    state.validated_tid: int | None = None
    state.validated_op: str | None = None
    state.result = _owner._base_result(None, None)
    state.observations: preflight.Observations | None = None
    state.graph_bytes_holder: dict[str, Any] = {"bytes": None, "legacy_top": None}
    state.policy_default_route: str | None = None

    pass_token1 = _owner.commit._PASS_CACHE.set({})
    try:
        _task_origin_entry_inputs._validate_task_origin_inputs(_owner, state)
        _task_origin_entry_inputs._observe_taskmaster_origin_triplet(_owner, state)
        _task_origin_governance._observe_task_governance_inputs(_owner, state)
        _task_origin_governance._classify_frozen_task_origin_governance(_owner, state)
    except _owner.codec.CodecError as error:
        diag_dict = error.diagnostic.to_dict()
        if diag_dict.get("entity_id") is None and state.validated_tid is not None:
            diag_dict["entity_id"] = str(state.validated_tid)
        actual_obj = diag_dict.get("actual")
        expected_obj = diag_dict.get("expected")
        if (type(actual_obj) is dict and actual_obj.get("route_required") == "B") or (
            type(expected_obj) is dict and expected_obj.get("route_required") == "B"
        ):
            state.result["route_required"] = "B"
        elif state.result["route_required"] is None and state.policy_default_route == "B":
            state.result["route_required"] = "B"
        state.result["route"] = "blocked"
        state.result["ok"] = False
        state.result["applicable_set_digest"] = None
        state.result["diagnostics"].append(diag_dict)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as error:
        state.result["route"] = "blocked"
        state.result["ok"] = False
        state.result["applicable_set_digest"] = None
        state.result["diagnostics"].append(
            _owner._diag(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.validated_tid) if state.validated_tid is not None else None,
                expected="complete readable Task origin resolution inputs",
                actual=f"{type(error).__name__}: {error}",
            )
        )
    finally:
        _owner.commit._PASS_CACHE.reset(pass_token1)

    # Final double-read drift check without writing any lock or directory.
    if before_reread is not None:
        before_reread()
    pass_token2 = _owner.commit._PASS_CACHE.set({})
    try:
        _task_origin_reread._reread_task_origin_observations(_owner, state)
    finally:
        _owner.commit._PASS_CACHE.reset(pass_token2)

    # Re-assert mandatory non-authorization invariants.
    for key, val in _owner.AUTHORIZATION_FLAGS.items():
        state.result[key] = val
    state.result["authorization"] = dict(_owner.AUTHORIZATION_FLAGS)
    return state.result
