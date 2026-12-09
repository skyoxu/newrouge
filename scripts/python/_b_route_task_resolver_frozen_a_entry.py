"""Task resolver frozen a entry."""

from __future__ import annotations

from _b_route_task_resolver_frozen_a_state import FrozenATaskObservation
from pathlib import Path
from typing import Any
import _b_route_task_resolver_frozen_a_admission as _frozen_a_admission
import _b_route_task_resolver_frozen_a_reference_inventory as _frozen_a_reference_inventory
import _b_route_task_resolver_frozen_a_snapshot_evidence as _frozen_a_snapshot_evidence


def _resolve_frozen_a_candidate(
    _owner, *, root: Path, observations: preflight.Observations, policy: dict[str, Any],
    origins: dict[str, Any], task_id: int, operation: str | None, live_task_def_digest: str,
    task_b_traces: list[str], task_na_labels: list[str],
    unapplied_ops: list[tuple[dict[str, Any], set[str], set[str]]],
) -> dict[str, Any]:
    state = FrozenATaskObservation(
        root, observations, policy, origins, task_id, operation, live_task_def_digest,
        task_b_traces, task_na_labels, unapplied_ops,
    )
    _frozen_a_admission._validate_frozen_a_admission(_owner, state)
    _frozen_a_reference_inventory._observe_frozen_a_authority_references(_owner, state)
    _frozen_a_reference_inventory._verify_frozen_a_task_scope(_owner, state)
    _frozen_a_snapshot_evidence._verify_frozen_a_candidate_snapshots(_owner, state)
    return {
        "frozen_a_boundary": {
            "verified": True,
            "allowed_a_operations": state.allowed_a_ops,
            "a_write_allowed": state.a_write_allowed,
            "default_route": state.switch["default_route"],
            "matched_frozen_refs": state.matched_refs,
            "source_scope_verified": True,
            "projection_verified": True,
        },
        "non_overlapping_unapplied_operations": state.non_overlapping_ops,
    }
