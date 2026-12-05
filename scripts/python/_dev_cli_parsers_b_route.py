#!/usr/bin/env python3
"""B-route subparser registration helpers for dev_cli."""

from __future__ import annotations

import argparse
import importlib
from typing import Any, Callable, Mapping

BRouteParserSpec = tuple[str, str, str, str, str]

B_ROUTE_EPIC3_SPECS: tuple[BRouteParserSpec, ...] = (
    (
        "b-route-task-preview",
        "Read-only 3C reuse inventory and real-gap task-change preview; no write/apply",
        "preview_b_route_task_changes",
        "register_arguments",
        "cmd_b_route_task_preview",
    ),
    (
        "b-route-task-compile",
        "Governed 3C triplet compilation and 3C binding (9 stages); no default B activation",
        "compile_b_route_tasks",
        "register_arguments",
        "cmd_b_route_task_compile",
    ),
    (
        "b-route-task-origin",
        "Read-only zero-write unified Task origin and applicable plan-set resolver; no execution authorization",
        "resolve_b_route_task_origin",
        "register_arguments",
        "cmd_b_route_task_origin",
    ),
    (
        "b-route-chapter4-binding",
        "Governed Chapter 4 production contract and four-part binding refinement (10 stages); no default B activation",
        "refine_b_route_chapter4_binding",
        "register_arguments",
        "cmd_b_route_chapter4_binding",
    ),
    (
        "b-route-input-set",
        "Read-only common InputSet and freshness resolver with optional business-scope guard; no execution authorization",
        "resolve_b_route_input_set",
        "register_arguments",
        "cmd_b_route_input_set",
    ),
    (
        "b-route-stage5-obligations",
        "Governed Stage-5 MVG obligations or legal other_verification binding (10 stages); no default B activation",
        "bind_b_route_stage5_obligations",
        "register_arguments",
        "cmd_b_route_stage5_obligations",
    ),
    (
        "b-route-chapter5-readiness",
        "B-route Chapter 5 same-source reconciliation and readiness gate; no default B activation",
        "reconcile_b_route_chapter5_readiness",
        "register_arguments",
        "cmd_b_route_chapter5_readiness",
    ),
    (
        "b-route-chapter6-gate",
        "Read-only unified B-route Chapter 6 execution gate; no runtime verification or default B activation",
        "check_b_route_chapter6_gate",
        "register_arguments",
        "cmd_b_route_chapter6_gate",
    ),
    (
        "b-route-defect-routing",
        "Read-only B-route defect routing, anti-disguise guard, and governed handoff; no upstream auto-rerun or runtime verification",
        "check_b_route_defect_routing",
        "register_arguments",
        "cmd_b_route_defect_routing",
    ),
    (
        "b-route-chapter7-slice",
        "Read-only B-route target-slice Chapter 7 UI closure, evidence reuse, and governed handoff; no global Knowledge refresh",
        "check_b_route_chapter7_slice",
        "register_arguments",
        "cmd_b_route_chapter7_slice",
    ),
    (
        "b-route-entrypoint-parity",
        "Read-only B-route five-entrypoint parity, page gate verifier, and Epic 3 -> Epic 4 handoff",
        "check_b_route_entrypoint_parity",
        "register_arguments",
        "cmd_b_route_entrypoint_parity",
    ),
)

B_ROUTE_EPIC45_SPECS: tuple[BRouteParserSpec, ...] = (
    (
        "b-route-impact-closure",
        "Read-only B-route governed reverse impact closure and selective proof revalidation",
        "compute_b_route_impact_closure",
        "register_arguments",
        "cmd_b_route_impact_closure",
    ),
    (
        "b-route-verification-scope",
        "Read-only B-route executable three-tier VerificationScope build, validation and drift revalidation",
        "build_b_route_verification_scope",
        "register_arguments",
        "cmd_b_route_verification_scope",
    ),
    (
        "b-route-completion-verdict",
        "Read-only B-route completion verdict separating Task-local, target-Flow, cumulative full-MVG milestone, and legal non-Flow completion",
        "check_b_route_completion_verdict",
        "register_arguments",
        "cmd_b_route_completion_verdict",
    ),
    (
        "b-route-knowledge-projection",
        "Read-only B-route derived Knowledge projection separating planning, implementation, runtime state and evidence levels with snapshot identity",
        "query_b_route_knowledge_projection",
        "register_arguments",
        "cmd_b_route_knowledge_projection",
    ),
    (
        "b-route-planning-page",
        "Stage-true B-route planning page actions: Task-free 3A/3B, gated 3C and Story 3.12 Chapter 6, budget-preserving resume and verbatim six-field diagnostics",
        "query_b_route_planning_page",
        "register_arguments",
        "cmd_b_route_planning_page",
    ),
    (
        "b-route-observability",
        "Read-only B-route 5-axis process observability, observed-vs-unknown timing/budget separation, three disjoint reuse classes, stop-loss signals and unified six-field diagnostics",
        "query_b_route_observability",
        "register_arguments",
        "cmd_b_route_observability",
    ),
    (
        "b-route-consumer-alignment",
        "Read-only Story 4.9 ten-group consumer alignment, five-state contract probes, docs/skills/ADR audit, clean-clone layout check, and reconstructable pre-switch coverage report",
        "audit_b_route_consumer_alignment",
        "register_arguments",
        "cmd_b_route_consumer_alignment",
    ),
    (
        "b-route-e2e-matrix",
        "Read-only Story 4.10 Windows fault injection, shared-change Flow A/B evolution, shared evidence authenticity, cross-surface parity, and Epic 5 handoff verification matrix",
        "verify_b_route_e2e_fault_matrix",
        "register_arguments",
        "cmd_b_route_e2e_matrix",
    ),
    (
        "b-route-reward-scope",
        "Read-only Story 5.1 Reward real-change gap, reuse boundary, pre-Task proof, and committed baseline verifier",
        "inventory_b_route_reward_scope",
        "register_arguments",
        "cmd_b_route_reward_scope",
    ),
    (
        "b-route-reward-adoption-verify",
        "Read-only Story 5.2 Reward pre-Task formal adoption, cross-session replay/drift, three-surface parity, and Stage-3B gate matrix verifier",
        "verify_b_route_reward_no_task_adoption",
        "register_arguments",
        "cmd_b_route_reward_adoption_verify",
    ),
    (
        "b-route-reward-binding-verify",
        "Read-only Story 5.3 Reward incremental Task compilation, Stage-4/5 binding, Chapter 5 readiness, and Chapter 6 gate verifier",
        "verify_b_route_reward_incremental_binding",
        "register_arguments",
        "cmd_b_route_reward_binding_verify",
    ),
    (
        "b-route-reward-core-verify",
        "Read-only Story 5.4 Reward controlled production commands, immutable snapshot, BCL purity, and Story 5.5 handoff verifier",
        "verify_b_route_reward_core_commands",
        "register_arguments",
        "cmd_b_route_reward_core_verify",
    ),
    (
        "b-route-reward-adapter-verify",
        "Read-only Story 5.5 Reward native scene C# thin adapter, GDScript production decoupling, static wiring, and Story 5.6/5.7 handoff verifier",
        "verify_b_route_reward_thin_adapter",
        "register_arguments",
        "cmd_b_route_reward_adapter_verify",
    ),
    (
        "b-route-reward-continue-verify",
        "Read-only Story 5.6 Reward re-entry, ADR-0032 Continue boundary recovery, atomic write, and Story 5.7 handoff verifier",
        "verify_b_route_reward_continue_recovery",
        "register_arguments",
        "cmd_b_route_reward_continue_verify",
    ),
    (
        "b-route-reward-dual-path-verify",
        "Read-only Story 5.7 Windows real-input Reward dual-path evidence, AC-BR-01..23 audit, 7-dimension matrix, and manual boundary verifier",
        "verify_b_route_reward_dual_path_evidence",
        "register_arguments",
        "cmd_b_route_reward_dual_path_verify",
    ),
    (
        "b-route-default-switch",
        "Governed Story 5.8 default-B policy switch inspect, isolated rehearsal, and catalog-last commit CLI (new work defaults to B while bounded legacy A stays active)",
        "verify_b_route_default_switch",
        "register_switch_arguments",
        "cmd_b_route_default_switch",
    ),
    (
        "b-route-default-switch-verify",
        "Read-only Story 5.8 default-B policy switch, compensation rehearsal, post-switch enforcement, and doc/Skill sync verifier",
        "verify_b_route_default_switch",
        "register_arguments",
        "cmd_b_route_default_switch_verify",
    ),
    (
        "b-route-a-exit-gate",
        "Read-only Story 5.9 unified A-exit eligibility gate and post-allow drift re-verification CLI",
        "check_b_route_a_exit_gate",
        "register_arguments",
        "cmd_b_route_a_exit_gate",
    ),
    (
        "b-route-a-revocation",
        "Governed Story 5.10 conditional A-write revocation, bounded-block proof, and 3-requirement completion truth CLI",
        "revoke_b_route_a_compatibility",
        "register_arguments",
        "cmd_b_route_a_revocation",
    ),
    (
        "b-route-migration-closeout",
        "Read-only Story 5.11 compensation counterexamples, selective invalidation, and honest migration closeout CLI",
        "verify_b_route_migration_closeout",
        "register_arguments",
        "cmd_b_route_migration_closeout",
    ),
)

B_ROUTE_HELPS: dict[str, str] = {
    name: help_text for name, help_text, _, _, _ in (*B_ROUTE_EPIC3_SPECS, *B_ROUTE_EPIC45_SPECS)
}


def _wire_b_route_specs(
    sub: Any,
    cli_mod: Any,
    specs: tuple[BRouteParserSpec, ...],
    precreated: Mapping[str, argparse.ArgumentParser] | None = None,
) -> None:
    for cmd_name, help_text, mod_name, reg_attr, handler_attr in specs:
        parser_obj = precreated[cmd_name] if precreated and cmd_name in precreated else sub.add_parser(cmd_name, help=help_text)
        register_fn = getattr(importlib.import_module(mod_name), reg_attr)
        register_fn(parser_obj)
        parser_obj.set_defaults(func=getattr(cli_mod, handler_attr))


def register_b_route_parsers(
    sub: Any,
    cli_mod: Any,
    *,
    precreate_epic3: Callable[[Any, Mapping[str, str]], Mapping[str, argparse.ArgumentParser]] | None = None,
) -> None:
    preflight_parser = sub.add_parser("b-route-preflight", help="Read-only B-route migration preview; no apply")
    for option in ("root", "epics", "protection-input", "candidate", "intents", "run-id"):
        preflight_parser.add_argument("--" + option, required=True)

    sources_parser = sub.add_parser("b-route-sources", help="3A source prepare/account/audit/verify; no formal adoption authority")
    from _b_route_sources import register_arguments as register_sources_arguments

    register_sources_arguments(sources_parser)

    adoption_parser = sub.add_parser(
        "b-route-adoption",
        help="Explicit adoption review/prepare/commit/read; optional inspect/read context, no default B activation",
    )
    from b_route_adoption import register_arguments as register_adoption_arguments

    register_adoption_arguments(adoption_parser)

    epic3_parsers = precreate_epic3(sub, B_ROUTE_HELPS) if precreate_epic3 is not None else None
    _wire_b_route_specs(sub, cli_mod, B_ROUTE_EPIC3_SPECS, epic3_parsers)
    _wire_b_route_specs(sub, cli_mod, B_ROUTE_EPIC45_SPECS)
