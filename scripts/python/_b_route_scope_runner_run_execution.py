"""Scope runner run execution."""

from __future__ import annotations

import _b_route_scope_runner_dispatch_other_verification as _dispatch_other_verification
import _b_route_scope_runner_dispatch_state as _dispatch_state
import _b_route_scope_runner_dispatch_static_wiring as _dispatch_static_wiring
import _b_route_scope_runner_dotnet_dispatch as _dotnet_dispatch
import _b_route_scope_runner_gdunit_dispatch as _gdunit_dispatch
import _b_route_scope_runner_input_challenge_execution as _input_challenge_execution
import _b_route_scope_runner_run_snapshot as _run_snapshot
import _b_route_scope_runner_scheduled_receipt_requests as _scheduled_receipt_requests
import _b_route_scope_runner_scheduled_scope_deduplication as _scheduled_scope_deduplication
import _b_route_scope_runner_scheduled_scope_tests as _scheduled_scope_tests
import _b_route_scope_runner_scope_result_gate as _scope_result_gate


def _operate_under_scope_lease(_owner, state, _emit_event):
    if not _run_snapshot._recheck_live_scope_under_lease(_owner, state):
        return
    if not _run_snapshot._prepare_scoped_snapshot(_owner, state):
        return
    if not _run_snapshot._recheck_prepared_snapshot_scope(_owner, state):
        return
    if not _run_snapshot._validate_isolated_manifest(_owner, state):
        return

    _scheduled_scope_tests._collect_scope_executable_tests(_owner, state)
    _scheduled_scope_tests._select_requested_runtime_specs(_owner, state)
    _scheduled_scope_deduplication._merge_runtime_test_identities(_owner, state)
    _scheduled_receipt_requests._observe_scoped_execution_environment(_owner, state)
    requested = _scheduled_receipt_requests._describe_requested_scope_tests(_owner, state)
    _scheduled_receipt_requests._record_pending_scope_tests(_owner, state, requested)
    if not _dispatch_state._allow_scope_execution(_owner, state):
        return
    if not _dispatch_state._check_scope_durable_stop_loss(_owner, state):
        return

    _dispatch_state._initialize_scoped_dispatch(_owner, state)
    _dispatch_static_wiring._execute_scoped_static_wiring(_owner, state)
    _dispatch_other_verification._execute_scoped_other_verification(_owner, state)
    _dispatch_state._select_runtime_dispatch_inputs(_owner, state)
    _dotnet_dispatch._execute_scoped_dotnet(_owner, state, _emit_event)
    _gdunit_dispatch._execute_scoped_gdunit(_owner, state, _emit_event)
    _input_challenge_execution._run_scope_input_challenges(_owner, state, _emit_event)

    if not _run_snapshot._verify_scope_after_dispatch(_owner, state):
        return
    if _scope_result_gate._scope_receipt_can_pass(_owner, state):
        _scope_result_gate._record_passed_scope_execution(_owner, state)
