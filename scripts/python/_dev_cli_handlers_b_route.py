#!/usr/bin/env python3
"""B-route subcommand handlers for dev_cli."""

from __future__ import annotations

import argparse
import importlib
from typing import Callable

import dev_cli_builders as _builders


def _make_b_route_handler(
    handler_name: str,
    module_name: str,
    fn_name: str,
    builder_name: str,
    doc: str,
) -> Callable[[argparse.Namespace], int]:
    builder = getattr(_builders, builder_name)

    def _handler(args: argparse.Namespace) -> int:
        target_fn = getattr(importlib.import_module(module_name), fn_name)
        return target_fn(builder(args)[3:])

    _handler.__name__ = handler_name
    _handler.__doc__ = doc
    return _handler


def _run_validated_b_route_handler(
    args: argparse.Namespace,
    *,
    module_name: str,
    builder_name: str,
    command_name: str,
    expected_desc: str,
) -> int:
    import _b_route_codec as codec

    mod = importlib.import_module(module_name)
    builder = getattr(_builders, builder_name)
    try:
        argv = builder(args)[3:]
    except ValueError as exc:
        diag = codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.TARGET,
            command_name,
            expected_desc,
            str(exc),
            None,
        ).to_dict()
        mod._emit(mod._failure(diag))
        return 2
    return mod.main(argv)


def cmd_b_route_a_revocation(args: argparse.Namespace) -> int:
    """Run the governed Story 5.10 conditional A-write revocation and bounded-block CLI."""

    return _run_validated_b_route_handler(
        args,
        module_name="revoke_b_route_a_compatibility",
        builder_name="build_b_route_a_revocation_cmd",
        command_name="b-route-a-revocation",
        expected_desc="valid Story 5.10 b-route-a-revocation arguments",
    )


def cmd_b_route_migration_closeout(args: argparse.Namespace) -> int:
    """Run the read-only Story 5.11 compensation counterexamples and migration closeout CLI."""

    return _run_validated_b_route_handler(
        args,
        module_name="verify_b_route_migration_closeout",
        builder_name="build_b_route_migration_closeout_cmd",
        command_name="b-route-migration-closeout",
        expected_desc="valid Story 5.11 b-route-migration-closeout arguments",
    )


_SIMPLE_B_ROUTE_HANDLER_SPECS: tuple[tuple[str, str, str, str, str], ...] = (
    ("cmd_b_route_task_preview", "preview_b_route_task_changes", "main", "build_b_route_task_preview_cmd", "Run the read-only 3C B-route task-change preview CLI."),
    ("cmd_b_route_task_compile", "compile_b_route_tasks", "main", "build_b_route_task_compile_cmd", "Run the governed 3C B-route triplet compilation and binding CLI."),
    ("cmd_b_route_task_origin", "resolve_b_route_task_origin", "main", "build_b_route_task_origin_cmd", "Run the read-only zero-write B-route Task origin and applicable plan-set resolver CLI."),
    ("cmd_b_route_chapter4_binding", "refine_b_route_chapter4_binding", "main", "build_b_route_chapter4_binding_cmd", "Run the governed Chapter 4 production contract and four-part binding refinement CLI."),
    ("cmd_b_route_input_set", "resolve_b_route_input_set", "main", "build_b_route_input_set_cmd", "Run the read-only B-route common InputSet and freshness resolver CLI."),
    ("cmd_b_route_stage5_obligations", "bind_b_route_stage5_obligations", "main", "build_b_route_stage5_obligations_cmd", "Run the governed Stage-5 MVG obligations or legal other_verification binding CLI."),
    ("cmd_b_route_chapter5_readiness", "reconcile_b_route_chapter5_readiness", "main", "build_b_route_chapter5_readiness_cmd", "Run the B-route Chapter 5 same-source reconciliation and readiness CLI."),
    ("cmd_b_route_chapter6_gate", "check_b_route_chapter6_gate", "main", "build_b_route_chapter6_gate_cmd", "Run the read-only B-route Chapter 6 unified execution gate CLI."),
    ("cmd_b_route_defect_routing", "check_b_route_defect_routing", "main", "build_b_route_defect_routing_cmd", "Run the read-only B-route Chapter 6 defect routing and handoff CLI."),
    ("cmd_b_route_chapter7_slice", "check_b_route_chapter7_slice", "main", "build_b_route_chapter7_slice_cmd", "Run the read-only B-route target-slice Chapter 7 UI closure CLI."),
    ("cmd_b_route_entrypoint_parity", "check_b_route_entrypoint_parity", "main", "build_b_route_entrypoint_parity_cmd", "Run the read-only B-route five-entrypoint parity and Epic 3 -> Epic 4 handoff CLI."),
    ("cmd_b_route_impact_closure", "compute_b_route_impact_closure", "main", "build_b_route_impact_closure_cmd", "Run the read-only B-route governed reverse impact closure CLI."),
    ("cmd_b_route_verification_scope", "build_b_route_verification_scope", "main", "build_b_route_verification_scope_cmd", "Run the read-only B-route three-tier VerificationScope CLI."),
    ("cmd_b_route_completion_verdict", "check_b_route_completion_verdict", "main", "build_b_route_completion_verdict_cmd", "Run the read-only B-route Task/Flow/Milestone/non-Flow completion verdict CLI."),
    ("cmd_b_route_knowledge_projection", "query_b_route_knowledge_projection", "main", "build_b_route_knowledge_projection_cmd", "Run the read-only B-route derived Knowledge projection CLI."),
    ("cmd_b_route_planning_page", "query_b_route_planning_page", "main", "build_b_route_planning_page_cmd", "Run the stage-true B-route planning page CLI."),
    ("cmd_b_route_observability", "query_b_route_observability", "main", "build_b_route_observability_cmd", "Run the read-only B-route process observability & unified diagnostics CLI."),
    ("cmd_b_route_consumer_alignment", "audit_b_route_consumer_alignment", "main", "build_b_route_consumer_alignment_cmd", "Run the read-only B-route consumer alignment & pre-switch audit CLI."),
    ("cmd_b_route_e2e_matrix", "verify_b_route_e2e_fault_matrix", "main", "build_b_route_e2e_matrix_cmd", "Run the read-only Story 4.10 B-route E2E Windows fault & shared-change matrix CLI."),
    ("cmd_b_route_reward_scope", "inventory_b_route_reward_scope", "main", "build_b_route_reward_scope_cmd", "Run the read-only Story 5.1 Reward scope, reuse, and pre-Task boundary CLI."),
    ("cmd_b_route_reward_adoption_verify", "verify_b_route_reward_no_task_adoption", "main", "build_b_route_reward_adoption_verify_cmd", "Run the read-only Story 5.2 Reward pre-Task formal adoption verifier CLI."),
    ("cmd_b_route_reward_binding_verify", "verify_b_route_reward_incremental_binding", "main", "build_b_route_reward_binding_verify_cmd", "Run the read-only Story 5.3 Reward incremental Task & Stage-4/5 binding verifier CLI."),
    ("cmd_b_route_reward_core_verify", "verify_b_route_reward_core_commands", "main", "build_b_route_reward_core_verify_cmd", "Run the read-only Story 5.4 Reward controlled production commands & read-only state verifier CLI."),
    ("cmd_b_route_reward_adapter_verify", "verify_b_route_reward_thin_adapter", "main", "build_b_route_reward_adapter_verify_cmd", "Run the read-only Story 5.5 Reward native scene C# thin adapter verifier CLI."),
    ("cmd_b_route_reward_continue_verify", "verify_b_route_reward_continue_recovery", "main", "build_b_route_reward_continue_verify_cmd", "Run the read-only Story 5.6 Reward re-entry & Continue boundary recovery verifier CLI."),
    ("cmd_b_route_reward_dual_path_verify", "verify_b_route_reward_dual_path_evidence", "main", "build_verify_b_route_reward_dual_path_evidence_cmd", "Run the read-only Story 5.7 Windows real-input Reward dual-path evidence verifier CLI."),
    ("cmd_b_route_default_switch", "verify_b_route_default_switch", "switch_main", "build_b_route_default_switch_cmd", "Run the governed Story 5.8 default-B policy switch rehearsal/commit CLI."),
    ("cmd_b_route_default_switch_verify", "verify_b_route_default_switch", "main", "build_verify_b_route_default_switch_cmd", "Run the read-only Story 5.8 default-B policy switch verifier CLI."),
    ("cmd_b_route_a_exit_gate", "check_b_route_a_exit_gate", "main", "build_b_route_a_exit_gate_cmd", "Run the read-only Story 5.9 unified A-exit eligibility gate CLI."),
)

B_ROUTE_HANDLERS: dict[str, Callable[[argparse.Namespace], int]] = {
    handler_name: _make_b_route_handler(handler_name, module_name, fn_name, builder_name, doc)
    for handler_name, module_name, fn_name, builder_name, doc in _SIMPLE_B_ROUTE_HANDLER_SPECS
}
B_ROUTE_HANDLERS["cmd_b_route_a_revocation"] = cmd_b_route_a_revocation
B_ROUTE_HANDLERS["cmd_b_route_migration_closeout"] = cmd_b_route_migration_closeout

globals().update(B_ROUTE_HANDLERS)
