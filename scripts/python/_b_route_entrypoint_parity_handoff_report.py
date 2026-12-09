"""Entrypoint parity handoff report."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_entrypoint_parity_handoff_inputs as _handoff_inputs


def _evaluate_delivered_capabilities(_owner, consumer_ok_map, cli_ok_map, doc_ok_map, parity_all_ok):
    delivered_capabilities = {
        "task_change_preview_3c": (
            consumer_ok_map.get("scripts/python/_b_route_task_preview.py", False)
            and cli_ok_map.get("b-route-task-preview", False)
            and doc_ok_map.get("docs/workflows/b-route-task-preview.md", False)
        ),
        "governed_triplet_compilation_and_3c_binding": (
            consumer_ok_map.get("scripts/python/compile_b_route_tasks.py", False)
            and cli_ok_map.get("b-route-task-compile", False)
            and doc_ok_map.get("docs/workflows/b-route-task-compilation.md", False)
        ),
        "unified_task_origin_resolution": (
            consumer_ok_map.get("scripts/python/_b_route_task_resolver.py", False)
            and cli_ok_map.get("b-route-task-origin", False)
            and doc_ok_map.get("docs/workflows/b-route-task-origin-resolution.md", False)
        ),
        "chapter4_contract_and_four_part_binding": (
            consumer_ok_map.get("scripts/python/_b_route_chapter4_binding.py", False)
            and cli_ok_map.get("b-route-chapter4-binding", False)
            and doc_ok_map.get("docs/workflows/b-route-chapter4-binding.md", False)
        ),
        "shared_input_set_and_freshness": (
            consumer_ok_map.get("scripts/python/_b_route_input_set.py", False)
            and cli_ok_map.get("b-route-input-set", False)
            and doc_ok_map.get("docs/workflows/b-route-input-set-resolution.md", False)
        ),
        "stage5_mvg_and_nonflow_obligations": (
            consumer_ok_map.get("scripts/python/_b_route_stage5_obligations.py", False)
            and cli_ok_map.get("b-route-stage5-obligations", False)
            and doc_ok_map.get("docs/workflows/b-route-stage5-obligations.md", False)
        ),
        "chapter5_same_source_readiness": (
            consumer_ok_map.get("scripts/python/_b_route_chapter5_readiness.py", False)
            and cli_ok_map.get("b-route-chapter5-readiness", False)
            and doc_ok_map.get("docs/workflows/b-route-chapter5-readiness.md", False)
        ),
        "chapter6_unified_execution_gate_and_scope_leases": (
            consumer_ok_map.get("scripts/python/_b_route_chapter6_gate.py", False)
            and consumer_ok_map.get("scripts/python/run_single_task_chapter6_lane.py", False)
            and consumer_ok_map.get("scripts/sc/run_review_pipeline.py", False)
            and consumer_ok_map.get("scripts/sc/llm_review_needs_fix_fast.py", False)
            and consumer_ok_map.get("scripts/python/_mvg_obligations.py", False)
            and cli_ok_map.get("b-route-chapter6-gate", False)
            and doc_ok_map.get("docs/workflows/b-route-chapter6-gate.md", False)
        ),
        "chapter6_live_recovery_and_route_revalidation": (
            consumer_ok_map.get("scripts/python/_b_route_chapter6_recovery.py", False)
            and consumer_ok_map.get("scripts/python/resume_task.py", False)
            and consumer_ok_map.get("scripts/python/chapter6_route.py", False)
            and doc_ok_map.get("docs/workflows/b-route-chapter6-recovery.md", False)
        ),
        "defect_classification_and_stage_routing": (
            consumer_ok_map.get("scripts/python/_b_route_defect_routing.py", False)
            and cli_ok_map.get("b-route-defect-routing", False)
            and doc_ok_map.get("docs/workflows/b-route-defect-routing.md", False)
        ),
        "target_slice_chapter7_ui_closure": (
            consumer_ok_map.get("scripts/python/_b_route_chapter7_slice.py", False)
            and cli_ok_map.get("b-route-chapter7-slice", False)
            and doc_ok_map.get("docs/workflows/b-route-chapter7-slice.md", False)
        ),
        "page_and_five_entrypoint_parity": (
            consumer_ok_map.get("scripts/python/_b_route_entrypoint_parity.py", False)
            and consumer_ok_map.get("scripts/python/check_b_route_entrypoint_parity.py", False)
            and consumer_ok_map.get("scripts/python/_project_health_http.py", False)
            and consumer_ok_map.get("scripts/python/project_health_runtime.py", False)
            and cli_ok_map.get("b-route-entrypoint-parity", False)
            and doc_ok_map.get("docs/workflows/b-route-entrypoint-parity.md", False)
            and doc_ok_map.get("docs/workflows/project-health-knowledge.md", False)
            and doc_ok_map.get("docs/workflows/stable-public-entrypoints.md", False)
            and doc_ok_map.get("docs/workflows/script-entrypoints-index.md", False)
            and doc_ok_map.get("AGENTS.md", False)
            and parity_all_ok
        ),
    }
    return delivered_capabilities


def _handoff_evidence_gaps(_owner, missing_consumers, missing_cli, missing_docs, parity_all_ok, per_task_parity):
    diags: list[dict[str, Any]] = []
    if missing_consumers:
        diags.append(
            _owner._diag(
                _owner.codec.ReasonCode.FILE_NOT_FOUND,
                stage=_owner.codec.Stage.PATH,
                entity_id="epic3_consumers",
                expected=list(_owner.EPIC3_CONSUMERS),
                actual={"missing_consumers": missing_consumers},
            )
        )
    if missing_cli:
        diags.append(
            _owner._diag(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id="epic3_cli_commands",
                expected=list(_owner.EPIC3_CLI_COMMANDS),
                actual={"missing_cli": missing_cli},
                resume_ref="scripts/python/dev_cli.py",
            )
        )
    if missing_docs:
        diags.append(
            _owner._diag(
                _owner.codec.ReasonCode.FILE_NOT_FOUND,
                stage=_owner.codec.Stage.PATH,
                entity_id="epic3_owning_docs",
                expected=list(_owner.EPIC3_OWNING_DOCS),
                actual={"missing_docs": missing_docs},
            )
        )
    if not parity_all_ok:
        diags.append(
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id="epic3_per_task_parity",
                expected="parity_ok=True across all supplied task_ids",
                actual={"failed_tasks": [p.get("task_id") for p in per_task_parity if not p.get("parity_ok")]},
            )
        )
    return diags


def _extract_dev_cli_subcommands(_owner, dev_cli_path: Path) -> set[str]:
    if not dev_cli_path.is_file():
        return set()
    try:
        tree = _owner.ast.parse(dev_cli_path.read_text(encoding="utf-8"), filename=str(dev_cli_path))
    except (OSError, SyntaxError):
        return set()
    cmds: set[str] = set()
    for node in _owner.ast.walk(tree):
        if isinstance(node, _owner.ast.Call) and isinstance(node.func, _owner.ast.Attribute):
            if node.func.attr == "add_parser" and node.args:
                first = node.args[0]
                if isinstance(first, _owner.ast.Constant) and isinstance(first.value, str):
                    cmds.add(first.value)
    return cmds


def _verify_consumer_wiring(_owner, path: Path, required_symbols: tuple[str, ...]) -> tuple[bool, list[str]]:
    if not path.is_file():
        return False, list(required_symbols)
    try:
        src = path.read_text(encoding="utf-8")
        _owner.ast.parse(src, filename=str(path))
    except (OSError, SyntaxError):
        return False, list(required_symbols) or ["syntax_valid"]
    missing = [sym for sym in required_symbols if sym not in src]
    return len(missing) == 0, missing


def build_epic3_to_epic4_handoff(
    _owner,
    root: Path | str,
    *,
    task_ids: list[int | str] | None,
) -> dict[str, Any]:
    """Build an honest Epic 3 -> Epic 4 handoff summary dynamically verifying consumers, CLI, Skills, and docs."""
    started = _owner.time.monotonic()
    root_path = _owner.task_resolver._validate_root(Path(root))

    consumers_status, missing_consumers, consumer_ok_map = _handoff_inputs._audit_handoff_consumers(_owner, root_path)
    cli_status, missing_cli, cli_ok_map = _handoff_inputs._audit_handoff_cli(_owner, root_path)
    docs_status, missing_docs, doc_ok_map = _handoff_inputs._audit_handoff_docs(_owner, root_path)
    per_task_parity, traceable_event_refs = _handoff_inputs._audit_handoff_parity(_owner, root_path, task_ids)

    live_artifact_digests: dict[str, str | None] = {}
    for gov_rel in (
        _owner.records.CATALOG_PATH,
        _owner.task_resolver.ORIGINS_PATH,
        f"{_owner.records.BASE}/policy.v1.json",
    ):
        gp = root_path / gov_rel
        if gp.is_file():
            live_artifact_digests[gov_rel] = _owner._file_sha256_or_none(gp)

    parity_all_ok = all(bool(item.get("parity_ok")) for item in per_task_parity)

    delivered_capabilities = _evaluate_delivered_capabilities(_owner,
        consumer_ok_map, cli_ok_map, doc_ok_map, parity_all_ok,
    )
    diags = _handoff_evidence_gaps(_owner,
        missing_consumers, missing_cli, missing_docs, parity_all_ok, per_task_parity,
    )

    ok = (
        not missing_consumers
        and not missing_cli
        and not missing_docs
        and parity_all_ok
        and all(delivered_capabilities.values())
    )

    return {
        "schema_version": _owner.EPIC3_HANDOFF_SCHEMA,
        "ok": ok,
        "epic": "epic-3",
        "next_epic": "epic-4",
        "delivered_epic3_capabilities": delivered_capabilities,
        "unimplemented_epic4_epic5_capabilities": _owner.deepcopy(_owner.UNIMPLEMENTED_EPIC4_EPIC5_CAPABILITIES),
        "consumers": consumers_status,
        "cli_commands": cli_status,
        "owning_docs": docs_status,
        "missing_consumers": missing_consumers,
        "missing_cli": missing_cli,
        "missing_docs": missing_docs,
        "live_artifact_digests": live_artifact_digests,
        "traceable_event_refs": traceable_event_refs,
        "per_task_parity": per_task_parity,
        "claims_full_migration": False,
        "claims_cumulative_full_mvg": False,
        "flow_completed": False,
        "report_path": None,
        "diagnostics": diags,
        "metrics": {
            "active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6),
            "consumer_count": len(consumers_status),
            "cli_command_count": len(cli_status),
            "owning_doc_count": len(docs_status),
            "evaluated_task_count": len(per_task_parity),
        },
        **_owner.INVARIANT_FLAGS,
    }
