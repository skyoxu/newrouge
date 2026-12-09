"""Entrypoint parity page trigger."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from typing import Callable
import _b_route_entrypoint_parity_page_decision as _page_decision
import _b_route_entrypoint_parity_page_lease as _page_lease
import _b_route_entrypoint_parity_page_options as _page_options
import _b_route_entrypoint_parity_page_response as _page_response


def handle_page_b_route_trigger(
    _owner,
    root: Path | str,
    request: dict[str, Any],
    *,
    execute_runner: Callable[[dict[str, Any], ch6_gate.Chapter6ExecutionHandle], dict[str, Any]] | None,
) -> dict[str, Any]:
    """Shared page execution / recovery / route service invoked by POST /api/knowledge/b-route."""
    started = _owner.time.monotonic()
    options, rejection = _page_options._read_page_request_options(_owner, request, started)
    if rejection is not None:
        return rejection
    action, mode, preview, recommendation_only, ignored_cache_fields, forbidden_bypass = options
    arguments, rejection = _page_options._validate_page_trigger_arguments(_owner,
        root, request, started, action, mode, preview, recommendation_only, ignored_cache_fields, forbidden_bypass,
    )
    if rejection is not None:
        return rejection
    root_path, tid, operation = arguments
    inputs, rejection = _page_decision._resolve_page_execution_inputs(_owner,
        root_path, request, tid, operation, started, action, mode, preview, recommendation_only, ignored_cache_fields,
    )
    if rejection is not None:
        return rejection
    before_pointers, run_dir, effective_operation, enforce_stop_loss, should_acquire_lease = inputs
    decision, defect_res = _page_decision._evaluate_page_before_lease(_owner,
        root_path, tid, effective_operation, run_dir, action, recommendation_only, enforce_stop_loss,
    )
    rejection = _page_decision._page_admission_block(_owner,
        decision, defect_res, started, action, tid, mode, preview, recommendation_only, ignored_cache_fields,
    )
    if rejection is not None:
        return rejection
    lease_acquired = False
    locked_scope_ids = list(decision["scope_ids"])
    execution_result: dict[str, Any] | None = None

    if should_acquire_lease:
        admitted, rejection = _page_lease._execute_page_under_lease(_owner,
            root_path, tid, effective_operation, run_dir, action, recommendation_only, enforce_stop_loss,
            started, mode, preview, ignored_cache_fields, execute_runner, request, decision, defect_res,
        )
        if rejection is not None:
            return rejection
        decision, defect_res, locked_scope_ids, execution_result = admitted
        lease_acquired = True
    return _page_response._finish_admitted_page_trigger(_owner,
        root_path, before_pointers, decision, defect_res, action, tid, mode, preview, recommendation_only,
        ignored_cache_fields, started, locked_scope_ids, lease_acquired, execution_result,
    )
