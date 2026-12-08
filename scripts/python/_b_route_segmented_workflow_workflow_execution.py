"""Segmented workflow workflow execution."""

from __future__ import annotations

from pathlib import Path
import _b_route_segmented_workflow_workflow_prefix_restore as _workflow_prefix_restore
import _b_route_segmented_workflow_workflow_reservation as _workflow_reservation
import _b_route_segmented_workflow_workflow_verified_execution as _workflow_verified_execution


def execute_workflow(_owner, root, *, run_dir, plan):
    """Capture actual complete host authority before acquiring activity locks."""
    import _b_route_segmented_runtime as runtime
    with runtime.verified_run(root, run_dir, plan):
        return _owner._execute_verified(root, run_dir=run_dir, plan=plan)


def _execute_verified(_owner, root, *, run_dir, plan):
    """Actual shared dispatch; native activation is an independent prerequisite.

    No retry occurs here. Any exception after reservation remains charged and is
    handed to the original-owner journal. Model execution is never under a short
    metadata/registry lock. Session owns the original activity/run locks.
    """
    import _b_route_segmented_journal as journal
    import _b_route_segmented_requests as requests
    import _b_route_planning_runtime as runtime
    import _b_route_segmented_runtime as authority
    from _planning_execution_binding import receipt_from
    from _planning_skill_common import inspect_isolated_runner, run_isolated_model, _runner_prefix, atomic_json
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    plan = _owner.validate_plan(plan)
    _owner.verify_manifest(root, plan["manifest"])
    policy = _owner.policy_identity(root)
    results = {}
    with journal.open_workflow(root, run_dir=run_dir, plan=plan) as session:
        completed = _workflow_prefix_restore._restore_segmented_workflow_prefix(_owner, root, run_dir, plan, results, session)
        runner = _owner._safe(Path(_owner.__file__).resolve().parents[2], "scripts/python/" + authority._configured_segmented_runner_script())
        # Describe is a zero-model original owner call; never a backend fallback.
        with authority.source_only_runner(root, runner) as describe_transport:
            info = inspect_isolated_runner(runner, suppress_bytecode=True)
        description_provenance = authority.verify_runner_transport(root, describe_transport,
                                     logical_command=[*_runner_prefix(runner, suppress_bytecode=True), "--describe"])
        _owner._require(info.get("requested_reasoning_effort") == "high", "runner.high_required")
        for node in plan["nodes"][len(completed):]:
            envelope, request, reservation = _workflow_reservation._reserve_original_workflow_turn(_owner,
                root, run_dir, plan, node, results, session, policy, requests,
            )
            _workflow_verified_execution._execute_reserved_workflow_turn(_owner,
                root, run_dir, plan, node, results, session, policy, envelope, request, reservation,
                runner, info, description_provenance, requests, runtime, authority,
                receipt_from, run_isolated_model, atomic_json,
            )
        _owner.verify_manifest(root, plan["manifest"])
        _owner._require(_owner._same(policy, _owner.policy_identity(root)), "source_policy.final_closing")
        import _b_route_segmented_candidates as products
        candidate_proof = products.completion_proof(root, run_dir, plan, _owner._capture_prefix(root, plan, results))
        completion = _owner._completion(root, plan, results, candidate_proof)
        session.finalize(completion)
        return _owner.validate_completion(root, plan, completion)
