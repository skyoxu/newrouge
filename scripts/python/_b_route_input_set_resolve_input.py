"""Input set resolve input."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from typing import Callable
import _b_route_input_set_read_origin as _read_origin
import _b_route_input_set_resolve_resource_inputs as _resolve_resource_inputs
import _b_route_input_set_resolved_input_summary as _resolved_input_summary


def _resolve_once(
    _owner,
    *,
    root_path: Path,
    task_id: int,
    operation: str | None,
    candidate_binding: str | None,
    baseline_arg: dict[str, Any] | str | Path | None,
    lock_mode: str,
    before_reread: Callable[[], None] | None,
    candidate_overlay: dict[str, bytes] | None,
) -> tuple[dict[str, Any], bool]:
    """Run one pure read-only InputSet resolution pass. Returns (result, is_drift)."""
    result = _owner._base_result(task_id, operation, lock_mode=lock_mode)
    observations = _owner.preflight.Observations(root_path)
    entity_id = str(task_id)
    initial_graph_bytes: dict[str, bytes | None] | None = None

    read_pass_token = _owner.commit._PASS_CACHE.set({})
    try:
        origin, terminal = _read_origin._write_input_origin_summary(_owner, root_path, task_id, operation, result)
        if terminal is not None:
            return terminal
        unapplied_ops, initial_graph_bytes = _read_origin._read_input_pending_graph(_owner, root_path, observations, task_id)
        for b_rel in observations.scan("docs/planning/b-route"):
            observations.read(b_rel)

        _resolve_resource_inputs._observe_resolved_input_resources(_owner,
            root_path, observations, task_id, entity_id, origin, candidate_binding, candidate_overlay,
            result, unapplied_ops,
        )
        _resolved_input_summary._compare_resolved_input_baseline(_owner, observations, result, task_id, baseline_arg)

    except _owner.codec.CodecError as error:
        terminal = _resolved_input_summary._record_input_codec_failure(_owner, error, result, entity_id)
        if terminal is not None:
            return terminal
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as error:
        _resolved_input_summary._record_input_read_failure(_owner, error, result, entity_id)

    finally:
        _owner.commit._PASS_CACHE.reset(read_pass_token)

    return _resolved_input_summary._finish_input_resolution_with_reread(_owner,
        before_reread, observations, initial_graph_bytes, entity_id, result, task_id, operation, lock_mode,
    )
