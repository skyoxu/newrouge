#!/usr/bin/env python3
"""Developer CLI entry for the Godot+C# template.

This script provides stable subcommands that other tools (BMAD,
task-master-ai, Claude Code, Codex.CLI) can call instead of
reconstructing long Python/PowerShell commands.

All output messages are in English to keep logs uniform.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

# The read-only command must not create bytecode even without Python -B.
if len(sys.argv) > 1 and sys.argv[1] in {"b-route-preflight", "b-route-sources", "b-route-adoption", "b-route-task-preview", "b-route-task-compile", "b-route-task-origin", "b-route-chapter4-binding", "b-route-input-set", "b-route-stage5-obligations", "b-route-chapter5-readiness", "b-route-chapter6-gate", "b-route-defect-routing", "b-route-chapter7-slice", "b-route-entrypoint-parity", "b-route-impact-closure", "b-route-verification-scope", "b-route-completion-verdict", "b-route-knowledge-projection", "b-route-planning-page", "b-route-observability", "b-route-consumer-alignment", "b-route-e2e-matrix", "b-route-reward-scope", "b-route-reward-adoption-verify", "b-route-reward-binding-verify", "b-route-reward-core-verify", "b-route-reward-adapter-verify", "b-route-reward-continue-verify", "b-route-reward-dual-path-verify", "b-route-default-switch", "b-route-default-switch-verify", "b-route-a-exit-gate", "b-route-a-revocation", "b-route-migration-closeout", "run-mvg-acceptance"}:
    sys.dont_write_bytecode = True

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-sources":
    from account_b_route_sources import main as sources_main
    raise SystemExit(sources_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-adoption":
    from b_route_adoption import main as adoption_main
    raise SystemExit(adoption_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-task-preview":
    from preview_b_route_task_changes import main as task_preview_main
    raise SystemExit(task_preview_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-task-compile":
    from compile_b_route_tasks import main as task_compile_main
    raise SystemExit(task_compile_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-task-origin":
    from resolve_b_route_task_origin import main as task_origin_main
    raise SystemExit(task_origin_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-chapter4-binding":
    from refine_b_route_chapter4_binding import main as chapter4_binding_main
    raise SystemExit(chapter4_binding_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-input-set":
    from resolve_b_route_input_set import main as input_set_main
    raise SystemExit(input_set_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-stage5-obligations":
    from bind_b_route_stage5_obligations import main as stage5_obligations_main
    raise SystemExit(stage5_obligations_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-chapter5-readiness":
    from reconcile_b_route_chapter5_readiness import main as chapter5_readiness_main
    raise SystemExit(chapter5_readiness_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-chapter6-gate":
    from check_b_route_chapter6_gate import main as chapter6_gate_main
    raise SystemExit(chapter6_gate_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-defect-routing":
    from check_b_route_defect_routing import main as defect_routing_main
    raise SystemExit(defect_routing_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-chapter7-slice":
    from check_b_route_chapter7_slice import main as chapter7_slice_main
    raise SystemExit(chapter7_slice_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-entrypoint-parity":
    from check_b_route_entrypoint_parity import main as entrypoint_parity_main
    raise SystemExit(entrypoint_parity_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-impact-closure":
    from compute_b_route_impact_closure import main as impact_closure_main
    raise SystemExit(impact_closure_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-verification-scope":
    from build_b_route_verification_scope import main as verification_scope_main
    raise SystemExit(verification_scope_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-completion-verdict":
    from check_b_route_completion_verdict import main as completion_verdict_main
    raise SystemExit(completion_verdict_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-knowledge-projection":
    from query_b_route_knowledge_projection import main as knowledge_projection_main
    raise SystemExit(knowledge_projection_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-planning-page":
    from query_b_route_planning_page import main as planning_page_main
    raise SystemExit(planning_page_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-observability":
    from query_b_route_observability import main as observability_main
    raise SystemExit(observability_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-consumer-alignment":
    from audit_b_route_consumer_alignment import main as consumer_alignment_main
    raise SystemExit(consumer_alignment_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-e2e-matrix":
    from verify_b_route_e2e_fault_matrix import main as e2e_matrix_main
    raise SystemExit(e2e_matrix_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-reward-scope":
    from inventory_b_route_reward_scope import main as reward_scope_main
    raise SystemExit(reward_scope_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-reward-adoption-verify":
    from verify_b_route_reward_no_task_adoption import main as reward_adoption_verify_main
    raise SystemExit(reward_adoption_verify_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-reward-binding-verify":
    from verify_b_route_reward_incremental_binding import main as reward_binding_verify_main
    raise SystemExit(reward_binding_verify_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-reward-core-verify":
    from verify_b_route_reward_core_commands import main as reward_core_verify_main
    raise SystemExit(reward_core_verify_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-reward-adapter-verify":
    from verify_b_route_reward_thin_adapter import main as reward_adapter_verify_main
    raise SystemExit(reward_adapter_verify_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-reward-continue-verify":
    from verify_b_route_reward_continue_recovery import main as reward_continue_verify_main
    raise SystemExit(reward_continue_verify_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-reward-dual-path-verify":
    from verify_b_route_reward_dual_path_evidence import main as reward_dual_path_verify_main
    raise SystemExit(reward_dual_path_verify_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-default-switch":
    from verify_b_route_default_switch import switch_main as default_switch_main
    raise SystemExit(default_switch_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-default-switch-verify":
    from verify_b_route_default_switch import main as default_switch_verify_main
    raise SystemExit(default_switch_verify_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-a-exit-gate":
    from check_b_route_a_exit_gate import main as a_exit_gate_main
    raise SystemExit(a_exit_gate_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-a-revocation":
    from revoke_b_route_a_compatibility import main as a_revocation_main
    raise SystemExit(a_revocation_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "b-route-migration-closeout":
    from verify_b_route_migration_closeout import main as migration_closeout_main
    raise SystemExit(migration_closeout_main(sys.argv[2:]))

from dev_cli_builders import (
    DEFAULT_GATE_BUNDLE_TASK_FILES,
    build_check_directory_boundaries_cmd,
    build_detect_project_stage_cmd,
    build_doctor_project_cmd,
    build_gate_bundle_hard_cmd,
    build_legacy_ci_pipeline_cmd,
    build_new_decision_log_cmd,
    build_new_execution_plan_cmd,
    build_inspect_run_cmd,
    build_chapter6_route_cmd,
    build_create_prototype_scene_cmd,
    build_apply_chapter7_status_patch_cmd,
    build_run_chapter7_backlog_gap_cmd,
    build_preflight_cmd,
    build_project_health_scan_cmd,
    build_resume_task_cmd,
    build_run_single_task_chapter6_cmd,
    build_run_chapter7_ui_wiring_cmd,
    build_run_prototype_tdd_cmd,
    build_run_prototype_workflow_cmd,
    build_plan_capabilities_cmd,
    build_plan_mvg_cmd,
    build_b_route_task_preview_cmd,
    build_b_route_task_compile_cmd,
    build_b_route_task_origin_cmd,
    build_b_route_chapter4_binding_cmd,
    build_b_route_input_set_cmd,
    build_b_route_stage5_obligations_cmd,
    build_b_route_chapter5_readiness_cmd,
    build_b_route_chapter6_gate_cmd,
    build_b_route_defect_routing_cmd,
    build_b_route_chapter7_slice_cmd,
    build_b_route_entrypoint_parity_cmd,
    build_b_route_impact_closure_cmd,
    build_b_route_verification_scope_cmd,
    build_b_route_completion_verdict_cmd,
    build_b_route_knowledge_projection_cmd,
    build_b_route_planning_page_cmd,
    build_b_route_observability_cmd,
    build_b_route_consumer_alignment_cmd,
    build_b_route_e2e_matrix_cmd,
    build_b_route_reward_scope_cmd,
    build_b_route_reward_adoption_verify_cmd,
    build_b_route_reward_binding_verify_cmd,
    build_b_route_reward_core_verify_cmd,
    build_b_route_reward_adapter_verify_cmd,
    build_b_route_reward_continue_verify_cmd,
    build_verify_b_route_reward_dual_path_evidence_cmd,
    build_b_route_default_switch_cmd,
    build_verify_b_route_default_switch_cmd,
    build_b_route_a_exit_gate_cmd,
    build_b_route_a_revocation_cmd,
    build_b_route_migration_closeout_cmd,
    build_run_mvg_acceptance_cmd,
    build_quality_gates_cmd,
    build_run_dotnet_cmd,
    build_run_gdunit_full_cmd,
    build_run_gdunit_hard_cmd,
    build_serve_project_health_cmd,
    build_smoke_strict_cmd,
)
from local_hard_checks_harness import run_local_hard_checks
from solution_resolver import resolve_solution_path, resolve_test_solution_path


def run(cmd: list[str]) -> int:
    """Run a subprocess and return its exit code."""

    print(f"[dev_cli] running: {' '.join(cmd)}")
    proc = subprocess.run(cmd, text=True)
    return proc.returncode


def _create_openai_image_client(*, api_key: str, base_url: str, timeout: float):
    try:
        from openai import OpenAI  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"failed to import openai SDK: {exc}") from exc

    kwargs: dict[str, object] = {
        "api_key": api_key,
        "timeout": timeout,
    }
    if base_url:
        kwargs["base_url"] = base_url
    return OpenAI(**kwargs)


def _read_prompt(args: argparse.Namespace) -> str:
    if str(args.prompt or "").strip():
        return str(args.prompt).strip()
    if str(args.prompt_file or "").strip():
        return Path(args.prompt_file).read_text(encoding="utf-8").strip()
    raise ValueError("prompt is required via --prompt or --prompt-file")


def cmd_generate_image(args: argparse.Namespace) -> int:
    """Generate an image through the OpenAI-compatible image endpoint."""

    try:
        prompt = _read_prompt(args)
    except Exception as exc:  # noqa: BLE001
        print(f"[dev_cli] error: {exc}", file=sys.stderr)
        return 2

    model = str(
        args.model
        or os.environ.get("AIARTMIRROR_IMAGE_MODEL")
        or "gpt-image-2"
    ).strip() or "gpt-image-2"
    group = str(args.group or os.environ.get("AIARTMIRROR_IMAGE_GROUP") or "").strip()
    base_url = str(args.base_url or os.environ.get("AIARTMIRROR_BASE_URL") or "").strip()
    api_key_env = str(args.api_key_env or "AIARTMIRROR_API_KEY").strip() or "AIARTMIRROR_API_KEY"
    api_key = str(os.environ.get(api_key_env) or "").strip()
    output_path = Path(args.out)
    manifest_path = Path(args.manifest_out) if str(args.manifest_out or "").strip() else None

    manifest: dict[str, object] = {
        "prompt": prompt,
        "model": model,
        "group": group or None,
        "size": args.size,
        "quality": args.quality,
        "background": args.background or "",
        "output_format": args.output_format,
        "response_format": args.response_format,
        "api_key_env": api_key_env,
        "base_url": base_url or None,
        "out": str(output_path),
        "dry_run": bool(args.dry_run),
    }

    if args.dry_run:
        if manifest_path is not None:
            manifest_path.parent.mkdir(parents=True, exist_ok=True)
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("[dev_cli] generate-image dry-run complete")
        return 0

    if not api_key:
        print(f"[dev_cli] error: environment variable {api_key_env} is not set", file=sys.stderr)
        return 2

    try:
        client = _create_openai_image_client(api_key=api_key, base_url=base_url, timeout=float(args.timeout))
        request_kwargs: dict[str, object] = {
            "model": model,
            "prompt": prompt,
            "size": args.size,
            "quality": args.quality,
            "output_format": args.output_format,
            "response_format": args.response_format,
        }
        if args.background:
            request_kwargs["background"] = args.background
        if group:
            request_kwargs["extra_headers"] = {"X-Image-Group": group}
        response = client.images.generate(**request_kwargs)
    except Exception as exc:  # noqa: BLE001
        print(f"[dev_cli] error: image generation failed: {exc}", file=sys.stderr)
        return 1

    data = getattr(response, "data", None) or []
    first = data[0] if data else None
    if first is None:
        print("[dev_cli] error: image generation returned no image payload", file=sys.stderr)
        return 1

    image_b64 = str(getattr(first, "b64_json", "") or "").strip()
    if not image_b64:
        print("[dev_cli] error: only b64_json image responses are currently supported", file=sys.stderr)
        return 1

    image_bytes = base64.b64decode(image_b64)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(image_bytes)

    manifest["revised_prompt"] = str(getattr(first, "revised_prompt", "") or "").strip() or None
    manifest["created"] = getattr(response, "created", None)
    if manifest_path is not None:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"[dev_cli] generated image: {output_path}")
    return 0


def cmd_run_ci_basic(args: argparse.Namespace) -> int:
    """Run hard gate bundle, with optional legacy preflight appended."""

    task_files = list(args.task_file or DEFAULT_GATE_BUNDLE_TASK_FILES)
    gate_cmd = build_gate_bundle_hard_cmd(
        delivery_profile=args.delivery_profile,
        task_files=task_files,
        out_dir=args.out_dir,
        run_id=args.run_id,
    )

    rc = run(gate_cmd)
    if rc != 0 or not args.legacy_preflight:
        return rc

    if not args.godot_bin:
        print("[dev_cli] error: --godot-bin is required when --legacy-preflight is enabled", file=sys.stderr)
        return 2

    solution = resolve_test_solution_path(args.solution)
    return run(
        build_legacy_ci_pipeline_cmd(
            solution=solution,
            configuration=args.configuration,
            godot_bin=args.godot_bin,
        )
    )


def cmd_run_quality_gates(args: argparse.Namespace) -> int:
    """Run quality_gates.py all with optional hard GdUnit and smoke."""

    solution = resolve_test_solution_path(args.solution)
    return run(
        build_quality_gates_cmd(
            solution=solution,
            configuration=args.configuration,
            build_solutions=bool(args.build_solutions),
            godot_bin=args.godot_bin,
            delivery_profile=args.delivery_profile,
            task_files=list(args.task_file or []),
            out_dir=args.out_dir,
            run_id=args.run_id,
            gdunit_hard=bool(args.gdunit_hard),
            smoke=bool(args.smoke),
        )
    )


def cmd_run_gdunit_hard(args: argparse.Namespace) -> int:
    """Run hard GdUnit set (Adapters/Config + Security)."""

    return run(build_run_gdunit_hard_cmd(godot_bin=args.godot_bin, report_dir="logs/e2e/dev-cli/gdunit-hard"))


def cmd_run_gdunit_full(args: argparse.Namespace) -> int:
    """Run a broad GdUnit set (Adapters + Security + Integration + UI)."""

    return run(build_run_gdunit_full_cmd(godot_bin=args.godot_bin))


def cmd_run_preflight(args: argparse.Namespace) -> int:
    """Run local pre-flight checks (dotnet --info + core tests)."""

    return run(build_preflight_cmd(test_project=args.test_project, configuration=args.configuration))


def _acceptance_preflight_out_dir(task_id: str, stage: str, out_dir: str) -> Path:
    """Resolve the output directory for acceptance preflight artifacts."""

    if str(out_dir or "").strip():
        return Path(out_dir)
    task_label = f"task-{task_id}" if str(task_id or "").strip() else "task-current"
    return Path("logs") / "ci" / dt.date.today().isoformat() / f"acceptance-preflight-{task_label}-{stage}"


def _build_acceptance_preflight_cmd(script_name: str, *, task_id: str, stage: str, out_path: Path) -> list[str]:
    """Build one acceptance preflight command."""

    cmd = [
        "py",
        "-3",
        f"scripts/python/{script_name}",
        "--stage",
        stage,
        "--out",
        str(out_path).replace("\\", "/"),
    ]
    if str(task_id or "").strip():
        cmd.extend(["--task-id", str(task_id)])
    return cmd


REPO_ROOT = Path(__file__).resolve().parents[2]


def _enforce_dev_cli_task_gate(root: Path, task_id: str, *, consumer: str) -> int | None:
    """Enforce the unified Chapter 6 gate on task-scoped dev_cli subcommands."""
    if not str(task_id or "").strip():
        return None
    import _b_route_chapter6_gate as ch6_gate

    gate_res = ch6_gate.enforce_internal_script_gate(root, str(task_id), consumer=consumer)
    if not gate_res.get("ok"):
        print(ch6_gate.format_gate_block_message(consumer, gate_res), file=sys.stderr)
        print(json.dumps(gate_res, ensure_ascii=True, allow_nan=False, separators=(",", ":")))
        return 2
    return None


def cmd_run_acceptance_preflight(args: argparse.Namespace) -> int:
    """Run the lightweight acceptance refs + anchors preflight."""
    root = REPO_ROOT
    raw_tid = str(args.task_id or "")
    if not raw_tid.strip():
        import _b_route_chapter6_gate as ch6_gate

        presence = ch6_gate.detect_b_route_presence(root, None)
        if (
            presence.get("has_b_traces")
            or presence.get("capability_apply_pending")
            or presence.get("pending_journals")
            or presence.get("na_labels")
        ):
            print(
                "[run-acceptance-preflight] BLOCKED by b-route-chapter6-gate: "
                "--task-id is required on B-route repositories",
                file=sys.stderr,
            )
            print(
                json.dumps(
                    {
                        "ok": False,
                        "reason_code": "invalid_argument",
                        "reason": "task_id_required_on_b_route_repository",
                        "return_stage": "5",
                        "runtime_verified": False,
                        "default_b_enabled": False,
                    },
                    ensure_ascii=True,
                    allow_nan=False,
                    separators=(",", ":"),
                )
            )
            return 2
    else:
        blocked_rc = _enforce_dev_cli_task_gate(root, raw_tid, consumer="run-acceptance-preflight")
        if blocked_rc is not None:
            return blocked_rc

    out_dir = _acceptance_preflight_out_dir(task_id=args.task_id, stage=args.stage, out_dir=args.out_dir)
    refs_cmd = _build_acceptance_preflight_cmd(
        "validate_acceptance_refs.py",
        task_id=args.task_id,
        stage=args.stage,
        out_path=out_dir / "acceptance-refs.json",
    )
    refs_rc = run(refs_cmd)
    if refs_rc != 0:
        return refs_rc

    anchors_cmd = _build_acceptance_preflight_cmd(
        "validate_acceptance_anchors.py",
        task_id=args.task_id,
        stage=args.stage,
        out_path=out_dir / "acceptance-anchors.json",
    )
    return run(anchors_cmd)


def cmd_run_local_hard_checks(args: argparse.Namespace) -> int:
    """Run local hard checks via the protocolized harness wrapper."""

    task_files = list(args.task_file or DEFAULT_GATE_BUNDLE_TASK_FILES)
    solution = resolve_test_solution_path(args.solution)
    return run_local_hard_checks(
        solution=solution,
        configuration=args.configuration,
        godot_bin=args.godot_bin,
        delivery_profile=args.delivery_profile,
        task_files=task_files,
        out_dir=args.out_dir,
        run_id=args.run_id,
        timeout_sec=args.timeout_sec,
        skip_project_health=bool(args.skip_project_health),
        run_fn=run,
    )


def cmd_run_local_hard_checks_preflight(args: argparse.Namespace) -> int:
    """Run the lightweight 6.9 preflight: gate bundle + dotnet only."""

    task_files = list(args.task_file or DEFAULT_GATE_BUNDLE_TASK_FILES)
    gate_rc = run(
        build_gate_bundle_hard_cmd(
            delivery_profile=args.delivery_profile,
            task_files=task_files,
            out_dir=args.out_dir,
            run_id=args.run_id,
        )
    )
    if gate_rc != 0:
        return gate_rc

    solution = resolve_test_solution_path(args.solution)
    return run(build_run_dotnet_cmd(solution=solution, configuration=args.configuration))


def cmd_run_smoke_strict(args: argparse.Namespace) -> int:
    """Run strict headless smoke against Main scene."""

    return run(build_smoke_strict_cmd(godot_bin=args.godot_bin, timeout_sec=args.timeout_sec))


def cmd_new_execution_plan(args: argparse.Namespace) -> int:
    """Create a new execution plan scaffold."""

    return run(build_new_execution_plan_cmd(args))


def cmd_new_decision_log(args: argparse.Namespace) -> int:
    """Create a new decision log scaffold."""

    return run(build_new_decision_log_cmd(args))


def cmd_resume_task(args: argparse.Namespace) -> int:
    """Build a task-scoped recovery summary from the latest artifacts."""

    return run(build_resume_task_cmd(args))


def cmd_inspect_run(args: argparse.Namespace) -> int:
    """Inspect the latest local harness run and emit a recovery summary."""

    return run(build_inspect_run_cmd(args))


def cmd_chapter6_route(args: argparse.Namespace) -> int:
    """Route Chapter 6 rerun/stop-loss decisions through the stable recovery entrypoint."""

    return run(build_chapter6_route_cmd(args))


def cmd_run_single_task_chapter6(args: argparse.Namespace) -> int:
    """Run the Chapter 6 single-task orchestrator."""

    return run(build_run_single_task_chapter6_cmd(args))


def cmd_plan_capabilities(args: argparse.Namespace) -> int:
    """Run the post-Chapter-5 Capability planning stage machine."""
    return run(build_plan_capabilities_cmd(args))


def cmd_plan_mvg(args: argparse.Namespace) -> int:
    """Run the independent post-Capability MVG planning stage machine."""
    return run(build_plan_mvg_cmd(args))


def cmd_run_chapter7_ui_wiring(args: argparse.Namespace) -> int:
    """Run the Chapter 7 UI wiring orchestrator."""

    return run(build_run_chapter7_ui_wiring_cmd(args))


def cmd_run_chapter7_backlog_gap(args: argparse.Namespace) -> int:
    """Run the Chapter 7 backlog-gap analyzer."""

    return run(build_run_chapter7_backlog_gap_cmd(args))


def cmd_apply_chapter7_status_patch(args: argparse.Namespace) -> int:
    """Apply or dry-run a Chapter 7 task status patch contract."""

    return run(build_apply_chapter7_status_patch_cmd(args))


def cmd_run_prototype_tdd(args: argparse.Namespace) -> int:
    """Run a lightweight prototype-lane TDD loop."""

    return run(build_run_prototype_tdd_cmd(args))


def cmd_run_prototype_workflow(args: argparse.Namespace) -> int:
    """Run the top-level prototype workflow router."""

    return run(build_run_prototype_workflow_cmd(args))


def cmd_create_prototype_scene(args: argparse.Namespace) -> int:
    """Create a minimal Godot prototype scene scaffold."""

    return run(build_create_prototype_scene_cmd(args))


def cmd_detect_project_stage(args: argparse.Namespace) -> int:
    """Detect the current repo stage and refresh project-health artifacts."""

    return run(build_detect_project_stage_cmd(args))


def cmd_doctor_project(args: argparse.Namespace) -> int:
    """Run project doctor checks and refresh project-health artifacts."""

    return run(build_doctor_project_cmd(args))


def cmd_check_directory_boundaries(args: argparse.Namespace) -> int:
    """Run deterministic directory responsibility checks."""

    return run(build_check_directory_boundaries_cmd(args))


def cmd_project_health_scan(args: argparse.Namespace) -> int:
    """Run the full project-health scan and refresh the dashboard."""

    return run(build_project_health_scan_cmd(args))


def cmd_serve_project_health(args: argparse.Namespace) -> int:
    """Serve the local project-health dashboard on 127.0.0.1."""

    return run(build_serve_project_health_cmd(args))


def cmd_init_knowledge_catalog(args: argparse.Namespace) -> int:
    from init_knowledge_catalog import initialize
    result = initialize(Path(args.repo_root).resolve(), args.force, args.validate)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status") == "ok" else 1


def cmd_generate_knowledge_links(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve()
    if bool(args.write_task_refs):
        import _b_route_chapter6_gate as ch6_gate

        presence = ch6_gate.detect_b_route_presence(root, None)
        if (
            presence.get("has_b_traces")
            or presence.get("capability_apply_pending")
            or presence.get("pending_journals")
            or presence.get("na_labels")
        ):
            print(
                "[generate-knowledge-links] BLOCKED by b-route-chapter6-gate: "
                "--write-task-refs is forbidden on B-route repositories",
                file=sys.stderr,
            )
            print(
                json.dumps(
                    {
                        "ok": False,
                        "reason_code": "conflict",
                        "reason": "b_route_global_task_ref_write_forbidden",
                        "return_stage": "3C",
                        "runtime_verified": False,
                        "default_b_enabled": False,
                    },
                    ensure_ascii=True,
                    allow_nan=False,
                    separators=(",", ":"),
                )
            )
            return 2
        for tid in list(args.task_ids or []):
            blocked_rc = _enforce_dev_cli_task_gate(root, str(tid), consumer="generate-knowledge-links")
            if blocked_rc is not None:
                return blocked_rc
    from generate_knowledge_links import generate
    print(json.dumps(generate(root, set(args.task_ids or []), args.write_task_refs), ensure_ascii=False))
    return 0


def cmd_chapter6_knowledge(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve()
    blocked_rc = _enforce_dev_cli_task_gate(root, str(args.task_id), consumer="chapter6-knowledge")
    if blocked_rc is not None:
        return blocked_rc
    from dev_cli_builders import enforce_paid_api_opt_in
    enforce_paid_api_opt_in(args.llm_backend, allow_paid_api=getattr(args, "allow_paid_api", False), repo_root=args.repo_root)
    from chapter6_knowledge import run
    result = run(root, str(args.task_id), args.write_task_refs, args.semantic, args.llm_backend)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status") == "knowledge_captured" else 1


def cmd_publish_chapter6_semantics(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve()
    blocked_rc = _enforce_dev_cli_task_gate(root, str(args.task_id), consumer="publish-chapter6-semantics")
    if blocked_rc is not None:
        return blocked_rc
    from chapter6_semantic_publication import publish
    try:
        result = publish(root, str(args.task_id),
                         candidate_sha256=args.candidate_sha256, reviewed_by=args.reviewed_by,
                         review_note=args.review_note, confirm=args.confirm)
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps({'status': 'blocked', 'error': str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


def cmd_run_chapter3_guarded(args: argparse.Namespace) -> int:
    """Run one scripted Chapter 3 command inside the start/end attempt guard."""

    from run_chapter3_guarded import run_guarded
    command = list(args.command or [])
    if command and command[0] == "--":
        command = command[1:]
    try:
        rc, result = run_guarded(
            Path(args.repo_root).resolve(),
            trigger_run_id=args.trigger_run_id,
            command=command,
            triplet_status_on_success=args.triplet_status_on_success,
            write_planning=bool(args.write_planning_artifacts),
            publish_if_eligible=bool(args.publish_if_eligible),
        )
    except ValueError as exc:
        print(json.dumps({
            "schema_version": "chapter3.guarded-run-summary.v1",
            "status": "failed",
            "trigger_run_id": args.trigger_run_id,
            "reason": str(exc),
        }, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return rc


def cmd_run_chapter5_guarded(args: argparse.Namespace) -> int:
    """Run one scripted Chapter 5 command inside the start/end attempt guard."""

    from run_chapter5_guarded import run_guarded
    command = list(args.command or [])
    if command and command[0] == "--":
        command = command[1:]
    try:
        rc, result = run_guarded(
            Path(args.repo_root).resolve(),
            trigger_run_id=args.trigger_run_id,
            command=command,
            write_planning=bool(args.write_planning_artifacts),
            publish_if_eligible=bool(args.publish_if_eligible),
        )
    except ValueError as exc:
        print(json.dumps({
            "schema_version": "chapter5.guarded-run-summary.v1",
            "status": "failed",
            "trigger_run_id": args.trigger_run_id,
            "reason": str(exc),
        }, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return rc


def cmd_refresh_knowledge(args: argparse.Namespace) -> int:
    """Refresh a registered Chapter closure topology attempt/stable view."""

    from refresh_chapter_knowledge import begin_run_attempt, run as refresh
    root = Path(args.repo_root).resolve()
    try:
        if bool(args.begin_run):
            if args.write_planning_artifacts or args.publish_if_eligible:
                raise ValueError("--begin-run cannot write planning artifacts or publish")
            result = begin_run_attempt(
                root,
                source=args.source,
                trigger_run_id=args.trigger_run_id,
            )
        else:
            result = refresh(
                root,
                source=args.source,
                trigger_run_id=args.trigger_run_id,
                refresh_local=bool(args.refresh_local),
                write_planning=bool(args.write_planning_artifacts),
                publish_if_eligible=bool(args.publish_if_eligible),
                triplet_status=args.triplet_status,
                source_manifest_path=root / args.source_manifest,
                ledger_path=root / args.ledger,
                semantics_path=root / args.semantics,
                capabilities_path=root / args.capabilities,
                edges_path=root / args.edges,
                candidates_path=root / args.candidates,
                report_path=root / args.report,
                coverage_path=root / args.coverage,
                triplet_attestation_path=root / args.triplet_attestation,
                reconciliation_path=root / args.reconciliation,
                readiness_path=root / args.readiness,
            )
    except ValueError as exc:
        print(json.dumps({
            "source": args.source,
            "trigger_run_id": args.trigger_run_id,
            "local_refresh_status": "failed",
            "publication_status": "deferred",
            "publication_reason": str(exc),
        }, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    failed = (
        result.get("local_refresh_status") == "failed"
        or result.get("chapter_closure_status") == "knowledge_refresh_failed"
        or result.get("publication_status") == "failed"
    )
    return 2 if failed else 0


def cmd_b_route_task_preview(args: argparse.Namespace) -> int:
    """Run the read-only 3C B-route task-change preview CLI."""
    from preview_b_route_task_changes import main as task_preview_main

    return task_preview_main(build_b_route_task_preview_cmd(args)[3:])


def cmd_b_route_task_compile(args: argparse.Namespace) -> int:
    """Run the governed 3C B-route triplet compilation and binding CLI."""
    from compile_b_route_tasks import main as task_compile_main

    return task_compile_main(build_b_route_task_compile_cmd(args)[3:])


def cmd_b_route_task_origin(args: argparse.Namespace) -> int:
    """Run the read-only zero-write B-route Task origin and applicable plan-set resolver CLI."""
    from resolve_b_route_task_origin import main as task_origin_main

    return task_origin_main(build_b_route_task_origin_cmd(args)[3:])


def cmd_b_route_chapter4_binding(args: argparse.Namespace) -> int:
    """Run the governed Chapter 4 production contract and four-part binding refinement CLI."""
    from refine_b_route_chapter4_binding import main as chapter4_binding_main

    return chapter4_binding_main(build_b_route_chapter4_binding_cmd(args)[3:])


def cmd_b_route_input_set(args: argparse.Namespace) -> int:
    """Run the read-only B-route common InputSet and freshness resolver CLI."""
    from resolve_b_route_input_set import main as input_set_main

    return input_set_main(build_b_route_input_set_cmd(args)[3:])


def cmd_b_route_stage5_obligations(args: argparse.Namespace) -> int:
    """Run the governed Stage-5 MVG obligations or legal other_verification binding CLI."""
    from bind_b_route_stage5_obligations import main as stage5_obligations_main

    return stage5_obligations_main(build_b_route_stage5_obligations_cmd(args)[3:])


def cmd_b_route_chapter5_readiness(args: argparse.Namespace) -> int:
    """Run the B-route Chapter 5 same-source reconciliation and readiness CLI."""
    from reconcile_b_route_chapter5_readiness import main as chapter5_readiness_main

    return chapter5_readiness_main(build_b_route_chapter5_readiness_cmd(args)[3:])


def cmd_b_route_chapter6_gate(args: argparse.Namespace) -> int:
    """Run the read-only B-route Chapter 6 unified execution gate CLI."""
    from check_b_route_chapter6_gate import main as chapter6_gate_main

    return chapter6_gate_main(build_b_route_chapter6_gate_cmd(args)[3:])


def cmd_b_route_defect_routing(args: argparse.Namespace) -> int:
    """Run the read-only B-route Chapter 6 defect routing and handoff CLI."""
    from check_b_route_defect_routing import main as defect_routing_main

    return defect_routing_main(build_b_route_defect_routing_cmd(args)[3:])


def cmd_b_route_chapter7_slice(args: argparse.Namespace) -> int:
    """Run the read-only B-route target-slice Chapter 7 UI closure CLI."""
    from check_b_route_chapter7_slice import main as chapter7_slice_main

    return chapter7_slice_main(build_b_route_chapter7_slice_cmd(args)[3:])


def cmd_b_route_entrypoint_parity(args: argparse.Namespace) -> int:
    """Run the read-only B-route five-entrypoint parity and Epic 3 -> Epic 4 handoff CLI."""
    from check_b_route_entrypoint_parity import main as entrypoint_parity_main

    return entrypoint_parity_main(build_b_route_entrypoint_parity_cmd(args)[3:])


def cmd_b_route_impact_closure(args: argparse.Namespace) -> int:
    """Run the read-only B-route governed reverse impact closure CLI."""
    from compute_b_route_impact_closure import main as impact_closure_main

    return impact_closure_main(build_b_route_impact_closure_cmd(args)[3:])


def cmd_b_route_verification_scope(args: argparse.Namespace) -> int:
    """Run the read-only B-route three-tier VerificationScope CLI."""
    from build_b_route_verification_scope import main as verification_scope_main

    return verification_scope_main(build_b_route_verification_scope_cmd(args)[3:])


def cmd_b_route_completion_verdict(args: argparse.Namespace) -> int:
    """Run the read-only B-route Task/Flow/Milestone/non-Flow completion verdict CLI."""
    from check_b_route_completion_verdict import main as completion_verdict_main

    return completion_verdict_main(build_b_route_completion_verdict_cmd(args)[3:])


def cmd_b_route_knowledge_projection(args: argparse.Namespace) -> int:
    """Run the read-only B-route derived Knowledge projection CLI."""
    from query_b_route_knowledge_projection import main as knowledge_projection_main

    return knowledge_projection_main(build_b_route_knowledge_projection_cmd(args)[3:])


def cmd_b_route_planning_page(args: argparse.Namespace) -> int:
    """Run the stage-true B-route planning page CLI."""
    from query_b_route_planning_page import main as planning_page_main

    return planning_page_main(build_b_route_planning_page_cmd(args)[3:])


def cmd_b_route_observability(args: argparse.Namespace) -> int:
    """Run the read-only B-route process observability & unified diagnostics CLI."""
    from query_b_route_observability import main as observability_main

    return observability_main(build_b_route_observability_cmd(args)[3:])


def cmd_b_route_consumer_alignment(args: argparse.Namespace) -> int:
    """Run the read-only B-route consumer alignment & pre-switch audit CLI."""
    from audit_b_route_consumer_alignment import main as consumer_alignment_main

    return consumer_alignment_main(build_b_route_consumer_alignment_cmd(args)[3:])


def cmd_b_route_e2e_matrix(args: argparse.Namespace) -> int:
    """Run the read-only Story 4.10 B-route E2E Windows fault & shared-change matrix CLI."""
    from verify_b_route_e2e_fault_matrix import main as e2e_matrix_main

    return e2e_matrix_main(build_b_route_e2e_matrix_cmd(args)[3:])


def cmd_b_route_reward_scope(args: argparse.Namespace) -> int:
    """Run the read-only Story 5.1 Reward scope, reuse, and pre-Task boundary CLI."""
    from inventory_b_route_reward_scope import main as reward_scope_main

    return reward_scope_main(build_b_route_reward_scope_cmd(args)[3:])


def cmd_b_route_reward_adoption_verify(args: argparse.Namespace) -> int:
    """Run the read-only Story 5.2 Reward pre-Task formal adoption verifier CLI."""
    from verify_b_route_reward_no_task_adoption import main as reward_adoption_verify_main

    return reward_adoption_verify_main(build_b_route_reward_adoption_verify_cmd(args)[3:])


def cmd_b_route_reward_binding_verify(args: argparse.Namespace) -> int:
    """Run the read-only Story 5.3 Reward incremental Task & Stage-4/5 binding verifier CLI."""
    from verify_b_route_reward_incremental_binding import main as reward_binding_verify_main

    return reward_binding_verify_main(build_b_route_reward_binding_verify_cmd(args)[3:])


def cmd_b_route_reward_core_verify(args: argparse.Namespace) -> int:
    """Run the read-only Story 5.4 Reward controlled production commands & read-only state verifier CLI."""
    from verify_b_route_reward_core_commands import main as reward_core_verify_main

    return reward_core_verify_main(build_b_route_reward_core_verify_cmd(args)[3:])


def cmd_b_route_reward_adapter_verify(args: argparse.Namespace) -> int:
    """Run the read-only Story 5.5 Reward native scene C# thin adapter verifier CLI."""
    from verify_b_route_reward_thin_adapter import main as reward_adapter_verify_main

    return reward_adapter_verify_main(build_b_route_reward_adapter_verify_cmd(args)[3:])


def cmd_b_route_reward_continue_verify(args: argparse.Namespace) -> int:
    """Run the read-only Story 5.6 Reward re-entry & Continue boundary recovery verifier CLI."""
    from verify_b_route_reward_continue_recovery import main as reward_continue_verify_main

    return reward_continue_verify_main(build_b_route_reward_continue_verify_cmd(args)[3:])


def cmd_b_route_reward_dual_path_verify(args: argparse.Namespace) -> int:
    """Run the read-only Story 5.7 Windows real-input Reward dual-path evidence verifier CLI."""
    from verify_b_route_reward_dual_path_evidence import main as reward_dual_path_verify_main

    return reward_dual_path_verify_main(build_verify_b_route_reward_dual_path_evidence_cmd(args)[3:])


def cmd_b_route_default_switch(args: argparse.Namespace) -> int:
    """Run the governed Story 5.8 default-B policy switch rehearsal/commit CLI."""
    from verify_b_route_default_switch import switch_main as default_switch_main

    return default_switch_main(build_b_route_default_switch_cmd(args)[3:])


def cmd_b_route_default_switch_verify(args: argparse.Namespace) -> int:
    """Run the read-only Story 5.8 default-B policy switch verifier CLI."""
    from verify_b_route_default_switch import main as default_switch_verify_main

    return default_switch_verify_main(build_verify_b_route_default_switch_cmd(args)[3:])


def cmd_b_route_a_exit_gate(args: argparse.Namespace) -> int:
    """Run the read-only Story 5.9 unified A-exit eligibility gate CLI."""
    from check_b_route_a_exit_gate import main as a_exit_gate_main

    return a_exit_gate_main(build_b_route_a_exit_gate_cmd(args)[3:])


def cmd_b_route_a_revocation(args: argparse.Namespace) -> int:
    """Run the governed Story 5.10 conditional A-write revocation and bounded-block CLI."""
    import _b_route_codec as codec
    from revoke_b_route_a_compatibility import _emit, _failure, main as a_revocation_main

    try:
        argv = build_b_route_a_revocation_cmd(args)[3:]
    except ValueError as exc:
        diag = codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.TARGET,
            "b-route-a-revocation",
            "valid Story 5.10 b-route-a-revocation arguments",
            str(exc),
            None,
        ).to_dict()
        _emit(_failure(diag))
        return 2
    return a_revocation_main(argv)


def cmd_b_route_migration_closeout(args: argparse.Namespace) -> int:
    """Run the read-only Story 5.11 compensation counterexamples and migration closeout CLI."""
    import _b_route_codec as codec
    from verify_b_route_migration_closeout import _emit, _failure, main as migration_closeout_main

    try:
        argv = build_b_route_migration_closeout_cmd(args)[3:]
    except ValueError as exc:
        diag = codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.TARGET,
            "b-route-migration-closeout",
            "valid Story 5.11 b-route-migration-closeout arguments",
            str(exc),
            None,
        ).to_dict()
        _emit(_failure(diag))
        return 2
    return migration_closeout_main(argv)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Dev CLI for Godot+C# template (AI-friendly entrypoint)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    preflight_parser = sub.add_parser("b-route-preflight", help="Read-only B-route migration preview; no apply")
    for option in ("root", "epics", "protection-input", "candidate", "intents", "run-id"):
        preflight_parser.add_argument("--" + option, required=True)

    sources_parser = sub.add_parser("b-route-sources", help="3A source prepare/account/audit/verify; no formal adoption authority")
    from _b_route_sources import register_arguments as register_sources_arguments
    register_sources_arguments(sources_parser)

    adoption_parser = sub.add_parser("b-route-adoption", help="Explicit adoption review/prepare/commit/read; optional inspect/read context, no default B activation")
    from b_route_adoption import register_arguments as register_adoption_arguments
    register_adoption_arguments(adoption_parser)

    task_preview_parser = sub.add_parser("b-route-task-preview", help="Read-only 3C reuse inventory and real-gap task-change preview; no write/apply")
    from preview_b_route_task_changes import register_arguments as register_task_preview_arguments
    register_task_preview_arguments(task_preview_parser)
    task_preview_parser.set_defaults(func=cmd_b_route_task_preview)

    task_compile_parser = sub.add_parser("b-route-task-compile", help="Governed 3C triplet compilation and 3C binding (9 stages); no default B activation")
    from compile_b_route_tasks import register_arguments as register_task_compile_arguments
    register_task_compile_arguments(task_compile_parser)
    task_compile_parser.set_defaults(func=cmd_b_route_task_compile)

    task_origin_parser = sub.add_parser("b-route-task-origin", help="Read-only zero-write unified Task origin and applicable plan-set resolver; no execution authorization")
    from resolve_b_route_task_origin import register_arguments as register_task_origin_arguments
    register_task_origin_arguments(task_origin_parser)
    task_origin_parser.set_defaults(func=cmd_b_route_task_origin)

    chapter4_binding_parser = sub.add_parser("b-route-chapter4-binding", help="Governed Chapter 4 production contract and four-part binding refinement (10 stages); no default B activation")
    from refine_b_route_chapter4_binding import register_arguments as register_chapter4_binding_arguments
    register_chapter4_binding_arguments(chapter4_binding_parser)
    chapter4_binding_parser.set_defaults(func=cmd_b_route_chapter4_binding)

    input_set_parser = sub.add_parser("b-route-input-set", help="Read-only common InputSet and freshness resolver with optional business-scope guard; no execution authorization")
    from resolve_b_route_input_set import register_arguments as register_input_set_arguments
    register_input_set_arguments(input_set_parser)
    input_set_parser.set_defaults(func=cmd_b_route_input_set)

    stage5_obligations_parser = sub.add_parser("b-route-stage5-obligations", help="Governed Stage-5 MVG obligations or legal other_verification binding (10 stages); no default B activation")
    from bind_b_route_stage5_obligations import register_arguments as register_stage5_obligations_arguments
    register_stage5_obligations_arguments(stage5_obligations_parser)
    stage5_obligations_parser.set_defaults(func=cmd_b_route_stage5_obligations)

    chapter5_readiness_parser = sub.add_parser("b-route-chapter5-readiness", help="B-route Chapter 5 same-source reconciliation and readiness gate; no default B activation")
    from reconcile_b_route_chapter5_readiness import register_arguments as register_chapter5_readiness_arguments
    register_chapter5_readiness_arguments(chapter5_readiness_parser)
    chapter5_readiness_parser.set_defaults(func=cmd_b_route_chapter5_readiness)

    chapter6_gate_parser = sub.add_parser("b-route-chapter6-gate", help="Read-only unified B-route Chapter 6 execution gate; no runtime verification or default B activation")
    from check_b_route_chapter6_gate import register_arguments as register_chapter6_gate_arguments
    register_chapter6_gate_arguments(chapter6_gate_parser)
    chapter6_gate_parser.set_defaults(func=cmd_b_route_chapter6_gate)

    defect_routing_parser = sub.add_parser("b-route-defect-routing", help="Read-only B-route defect routing, anti-disguise guard, and governed handoff; no upstream auto-rerun or runtime verification")
    from check_b_route_defect_routing import register_arguments as register_defect_routing_arguments
    register_defect_routing_arguments(defect_routing_parser)
    defect_routing_parser.set_defaults(func=cmd_b_route_defect_routing)

    chapter7_slice_parser = sub.add_parser("b-route-chapter7-slice", help="Read-only B-route target-slice Chapter 7 UI closure, evidence reuse, and governed handoff; no global Knowledge refresh")
    from check_b_route_chapter7_slice import register_arguments as register_chapter7_slice_arguments
    register_chapter7_slice_arguments(chapter7_slice_parser)
    chapter7_slice_parser.set_defaults(func=cmd_b_route_chapter7_slice)

    entrypoint_parity_parser = sub.add_parser("b-route-entrypoint-parity", help="Read-only B-route five-entrypoint parity, page gate verifier, and Epic 3 -> Epic 4 handoff")
    from check_b_route_entrypoint_parity import register_arguments as register_entrypoint_parity_arguments
    register_entrypoint_parity_arguments(entrypoint_parity_parser)
    entrypoint_parity_parser.set_defaults(func=cmd_b_route_entrypoint_parity)

    impact_closure_parser = sub.add_parser("b-route-impact-closure", help="Read-only B-route governed reverse impact closure and selective proof revalidation")
    from compute_b_route_impact_closure import register_arguments as register_impact_closure_arguments
    register_impact_closure_arguments(impact_closure_parser)
    impact_closure_parser.set_defaults(func=cmd_b_route_impact_closure)

    verification_scope_parser = sub.add_parser("b-route-verification-scope", help="Read-only B-route executable three-tier VerificationScope build, validation and drift revalidation")
    from build_b_route_verification_scope import register_arguments as register_verification_scope_arguments
    register_verification_scope_arguments(verification_scope_parser)
    verification_scope_parser.set_defaults(func=cmd_b_route_verification_scope)

    completion_verdict_parser = sub.add_parser("b-route-completion-verdict", help="Read-only B-route completion verdict separating Task-local, target-Flow, cumulative full-MVG milestone, and legal non-Flow completion")
    from check_b_route_completion_verdict import register_arguments as register_completion_verdict_arguments
    register_completion_verdict_arguments(completion_verdict_parser)
    completion_verdict_parser.set_defaults(func=cmd_b_route_completion_verdict)

    knowledge_projection_parser = sub.add_parser("b-route-knowledge-projection", help="Read-only B-route derived Knowledge projection separating planning, implementation, runtime state and evidence levels with snapshot identity")
    from query_b_route_knowledge_projection import register_arguments as register_knowledge_projection_arguments
    register_knowledge_projection_arguments(knowledge_projection_parser)
    knowledge_projection_parser.set_defaults(func=cmd_b_route_knowledge_projection)

    planning_page_parser = sub.add_parser("b-route-planning-page", help="Stage-true B-route planning page actions: Task-free 3A/3B, gated 3C and Story 3.12 Chapter 6, budget-preserving resume and verbatim six-field diagnostics")
    from query_b_route_planning_page import register_arguments as register_planning_page_arguments
    register_planning_page_arguments(planning_page_parser)
    planning_page_parser.set_defaults(func=cmd_b_route_planning_page)

    observability_parser = sub.add_parser("b-route-observability", help="Read-only B-route 5-axis process observability, observed-vs-unknown timing/budget separation, three disjoint reuse classes, stop-loss signals and unified six-field diagnostics")
    from query_b_route_observability import register_arguments as register_observability_arguments
    register_observability_arguments(observability_parser)
    observability_parser.set_defaults(func=cmd_b_route_observability)

    consumer_alignment_parser = sub.add_parser("b-route-consumer-alignment", help="Read-only Story 4.9 ten-group consumer alignment, five-state contract probes, docs/skills/ADR audit, clean-clone layout check, and reconstructable pre-switch coverage report")
    from audit_b_route_consumer_alignment import register_arguments as register_consumer_alignment_arguments
    register_consumer_alignment_arguments(consumer_alignment_parser)
    consumer_alignment_parser.set_defaults(func=cmd_b_route_consumer_alignment)

    e2e_matrix_parser = sub.add_parser("b-route-e2e-matrix", help="Read-only Story 4.10 Windows fault injection, shared-change Flow A/B evolution, shared evidence authenticity, cross-surface parity, and Epic 5 handoff verification matrix")
    from verify_b_route_e2e_fault_matrix import register_arguments as register_e2e_matrix_arguments
    register_e2e_matrix_arguments(e2e_matrix_parser)
    e2e_matrix_parser.set_defaults(func=cmd_b_route_e2e_matrix)

    reward_scope_parser = sub.add_parser("b-route-reward-scope", help="Read-only Story 5.1 Reward real-change gap, reuse boundary, pre-Task proof, and committed baseline verifier")
    from inventory_b_route_reward_scope import register_arguments as register_reward_scope_arguments
    register_reward_scope_arguments(reward_scope_parser)
    reward_scope_parser.set_defaults(func=cmd_b_route_reward_scope)

    reward_adoption_parser = sub.add_parser("b-route-reward-adoption-verify", help="Read-only Story 5.2 Reward pre-Task formal adoption, cross-session replay/drift, three-surface parity, and Stage-3B gate matrix verifier")
    from verify_b_route_reward_no_task_adoption import register_arguments as register_reward_adoption_arguments
    register_reward_adoption_arguments(reward_adoption_parser)
    reward_adoption_parser.set_defaults(func=cmd_b_route_reward_adoption_verify)

    reward_binding_parser = sub.add_parser("b-route-reward-binding-verify", help="Read-only Story 5.3 Reward incremental Task compilation, Stage-4/5 binding, Chapter 5 readiness, and Chapter 6 gate verifier")
    from verify_b_route_reward_incremental_binding import register_arguments as register_reward_binding_arguments
    register_reward_binding_arguments(reward_binding_parser)
    reward_binding_parser.set_defaults(func=cmd_b_route_reward_binding_verify)

    reward_core_parser = sub.add_parser("b-route-reward-core-verify", help="Read-only Story 5.4 Reward controlled production commands, immutable snapshot, BCL purity, and Story 5.5 handoff verifier")
    from verify_b_route_reward_core_commands import register_arguments as register_reward_core_arguments
    register_reward_core_arguments(reward_core_parser)
    reward_core_parser.set_defaults(func=cmd_b_route_reward_core_verify)

    reward_adapter_parser = sub.add_parser("b-route-reward-adapter-verify", help="Read-only Story 5.5 Reward native scene C# thin adapter, GDScript production decoupling, static wiring, and Story 5.6/5.7 handoff verifier")
    from verify_b_route_reward_thin_adapter import register_arguments as register_reward_adapter_arguments
    register_reward_adapter_arguments(reward_adapter_parser)
    reward_adapter_parser.set_defaults(func=cmd_b_route_reward_adapter_verify)

    reward_continue_parser = sub.add_parser("b-route-reward-continue-verify", help="Read-only Story 5.6 Reward re-entry, ADR-0032 Continue boundary recovery, atomic write, and Story 5.7 handoff verifier")
    from verify_b_route_reward_continue_recovery import register_arguments as register_reward_continue_arguments
    register_reward_continue_arguments(reward_continue_parser)
    reward_continue_parser.set_defaults(func=cmd_b_route_reward_continue_verify)

    reward_dual_path_parser = sub.add_parser("b-route-reward-dual-path-verify", help="Read-only Story 5.7 Windows real-input Reward dual-path evidence, AC-BR-01..23 audit, 7-dimension matrix, and manual boundary verifier")
    from verify_b_route_reward_dual_path_evidence import register_arguments as register_reward_dual_path_arguments
    register_reward_dual_path_arguments(reward_dual_path_parser)
    reward_dual_path_parser.set_defaults(func=cmd_b_route_reward_dual_path_verify)

    default_switch_parser = sub.add_parser("b-route-default-switch", help="Governed Story 5.8 default-B policy switch inspect, isolated rehearsal, and catalog-last commit CLI (new work defaults to B while bounded legacy A stays active)")
    from verify_b_route_default_switch import register_switch_arguments as register_default_switch_arguments
    register_default_switch_arguments(default_switch_parser)
    default_switch_parser.set_defaults(func=cmd_b_route_default_switch)

    default_switch_verify_parser = sub.add_parser("b-route-default-switch-verify", help="Read-only Story 5.8 default-B policy switch, compensation rehearsal, post-switch enforcement, and doc/Skill sync verifier")
    from verify_b_route_default_switch import register_arguments as register_default_switch_verify_arguments
    register_default_switch_verify_arguments(default_switch_verify_parser)
    default_switch_verify_parser.set_defaults(func=cmd_b_route_default_switch_verify)

    a_exit_gate_parser = sub.add_parser("b-route-a-exit-gate", help="Read-only Story 5.9 unified A-exit eligibility gate and post-allow drift re-verification CLI")
    from check_b_route_a_exit_gate import register_arguments as register_a_exit_gate_arguments
    register_a_exit_gate_arguments(a_exit_gate_parser)
    a_exit_gate_parser.set_defaults(func=cmd_b_route_a_exit_gate)

    a_revocation_parser = sub.add_parser("b-route-a-revocation", help="Governed Story 5.10 conditional A-write revocation, bounded-block proof, and 3-requirement completion truth CLI")
    from revoke_b_route_a_compatibility import register_arguments as register_a_revocation_arguments
    register_a_revocation_arguments(a_revocation_parser)
    a_revocation_parser.set_defaults(func=cmd_b_route_a_revocation)

    migration_closeout_parser = sub.add_parser("b-route-migration-closeout", help="Read-only Story 5.11 compensation counterexamples, selective invalidation, and honest migration closeout CLI")
    from verify_b_route_migration_closeout import register_arguments as register_migration_closeout_arguments
    register_migration_closeout_arguments(migration_closeout_parser)
    migration_closeout_parser.set_defaults(func=cmd_b_route_migration_closeout)

    # run-ci-basic
    p_ci = sub.add_parser(
        "run-ci-basic",
        help="run hard gate bundle first; optionally append legacy ci_pipeline preflight",
    )
    p_ci.add_argument("--solution", default="auto")
    p_ci.add_argument("--configuration", default="Debug")
    p_ci.add_argument("--godot-bin", default="")
    p_ci.add_argument("--delivery-profile", default="")
    p_ci.add_argument("--task-file", action="append", default=[])
    p_ci.add_argument("--out-dir", default="")
    p_ci.add_argument("--run-id", default="")
    p_ci.add_argument("--legacy-preflight", action="store_true")
    p_ci.set_defaults(func=cmd_run_ci_basic)

    # run-quality-gates
    p_qg = sub.add_parser("run-quality-gates", help="run quality_gates.py all with optional GdUnit hard and smoke")
    p_qg.add_argument("--solution", default="auto")
    p_qg.add_argument("--configuration", default="Debug")
    p_qg.add_argument("--build-solutions", action="store_true")
    p_qg.add_argument("--godot-bin", default="")
    p_qg.add_argument("--delivery-profile", default="")
    p_qg.add_argument("--task-file", action="append", default=[])
    p_qg.add_argument("--out-dir", default="")
    p_qg.add_argument("--run-id", default="")
    p_qg.add_argument("--gdunit-hard", action="store_true")
    p_qg.add_argument("--smoke", action="store_true")
    p_qg.set_defaults(func=cmd_run_quality_gates)

    # run-local-hard-checks
    p_lh = sub.add_parser(
        "run-local-hard-checks",
        help="运行 gate bundle hard + run_dotnet；提供 --godot-bin 时追加 gdunit/smoke",
    )
    p_lh.add_argument("--solution", default="auto")
    p_lh.add_argument("--configuration", default="Debug")
    p_lh.add_argument("--godot-bin", default="")
    p_lh.add_argument("--delivery-profile", default="")
    p_lh.add_argument("--task-file", action="append", default=[])
    p_lh.add_argument("--out-dir", default="")
    p_lh.add_argument("--run-id", default="")
    p_lh.add_argument("--timeout-sec", type=int, default=5)
    p_lh.add_argument(
        "--skip-project-health",
        action="store_true",
        help="skip the repo-health prelude; required when local hard checks run as a Chapter 6 side effect",
    )
    p_lh.set_defaults(func=cmd_run_local_hard_checks)

    # run-local-hard-checks-preflight
    p_lhp = sub.add_parser(
        "run-local-hard-checks-preflight",
        help="在完整 local-hard-checks 前，仅运行 gate bundle hard + run_dotnet 预检",
    )
    p_lhp.add_argument("--solution", default="auto")
    p_lhp.add_argument("--configuration", default="Debug")
    p_lhp.add_argument("--delivery-profile", default="")
    p_lhp.add_argument("--task-file", action="append", default=[])
    p_lhp.add_argument("--out-dir", default="")
    p_lhp.add_argument("--run-id", default="")
    p_lhp.set_defaults(func=cmd_run_local_hard_checks_preflight)

    # run-gdunit-hard
    p_gh = sub.add_parser("run-gdunit-hard", help="run hard GdUnit set (Adapters/Config + Security)")
    p_gh.add_argument("--godot-bin", required=True)
    p_gh.set_defaults(func=cmd_run_gdunit_hard)

    # run-gdunit-full
    p_gf = sub.add_parser("run-gdunit-full", help="run broad GdUnit tests (Adapters+Security+Integration+UI)")
    p_gf.add_argument("--godot-bin", required=True)
    p_gf.set_defaults(func=cmd_run_gdunit_full)

    # generate-image
    p_gi = sub.add_parser(
        "generate-image",
        help="generate one image through the OpenAI-compatible image endpoint used by asset skills",
    )
    p_gi.add_argument("--prompt", default="")
    p_gi.add_argument("--prompt-file", default="")
    p_gi.add_argument("--out", required=True)
    p_gi.add_argument("--manifest-out", default="")
    p_gi.add_argument("--model", default="")
    p_gi.add_argument("--group", default="")
    p_gi.add_argument("--size", default="1024x1024")
    p_gi.add_argument("--quality", default="high")
    p_gi.add_argument("--output-format", default="png")
    p_gi.add_argument("--response-format", default="b64_json")
    p_gi.add_argument("--background", default="")
    p_gi.add_argument("--api-key-env", default="AIARTMIRROR_API_KEY")
    p_gi.add_argument("--base-url", default="")
    p_gi.add_argument("--timeout", type=float, default=120.0)
    p_gi.add_argument("--dry-run", action="store_true")
    p_gi.set_defaults(func=cmd_generate_image)

    # run-preflight
    p_pf = sub.add_parser("run-preflight", help="run local pre-flight checks (dotnet --info + core tests)")
    p_pf.add_argument("--test-project", default="Game.Core.Tests/Game.Core.Tests.csproj")
    p_pf.add_argument("--configuration", default="Debug")
    p_pf.set_defaults(func=cmd_run_preflight)

    # run-acceptance-preflight
    p_ap = sub.add_parser(
        "run-acceptance-preflight",
        help="run validate_acceptance_refs + validate_acceptance_anchors as one lightweight task preflight",
    )
    p_ap.add_argument("--task-id", default="")
    p_ap.add_argument("--stage", default="refactor", choices=["red", "green", "refactor"])
    p_ap.add_argument("--out-dir", default="")
    p_ap.set_defaults(func=cmd_run_acceptance_preflight)

    # run-smoke-strict
    p_sm = sub.add_parser("run-smoke-strict", help="run strict headless smoke against Main scene")
    p_sm.add_argument("--godot-bin", required=True)
    p_sm.add_argument("--timeout-sec", type=int, default=5)
    p_sm.set_defaults(func=cmd_run_smoke_strict)

    # new-execution-plan
    p_ep = sub.add_parser("new-execution-plan", help="create an execution plan scaffold")
    p_ep.add_argument("--title", required=True)
    p_ep.add_argument("--status", default="active", choices=["active", "paused", "done", "blocked"])
    p_ep.add_argument("--goal", default="TODO: describe goal")
    p_ep.add_argument("--scope", default="TODO: define scope")
    p_ep.add_argument("--current-step", default="TODO: define current step")
    p_ep.add_argument("--stop-loss", default="TODO: define stop-loss boundary")
    p_ep.add_argument("--next-action", default="TODO: define next action")
    p_ep.add_argument("--exit-criteria", default="TODO: define exit criteria")
    p_ep.add_argument("--adr", action="append", default=[])
    p_ep.add_argument("--decision-log", action="append", default=[])
    p_ep.add_argument("--task-id", default="")
    p_ep.add_argument("--run-id", default="")
    p_ep.add_argument("--latest-json", default="")
    p_ep.add_argument("--output", default="")
    p_ep.set_defaults(func=cmd_new_execution_plan)

    # new-decision-log
    p_dl = sub.add_parser("new-decision-log", help="create a decision log scaffold")
    p_dl.add_argument("--title", required=True)
    p_dl.add_argument("--status", default="proposed", choices=["proposed", "accepted", "superseded"])
    p_dl.add_argument("--why-now", default="TODO: explain why now")
    p_dl.add_argument("--context", default="TODO: capture context")
    p_dl.add_argument("--decision", default="TODO: record decision")
    p_dl.add_argument("--consequences", default="TODO: describe consequences")
    p_dl.add_argument("--recovery-impact", default="TODO: describe recovery impact")
    p_dl.add_argument("--validation", default="TODO: describe validation")
    p_dl.add_argument("--supersedes", default="none")
    p_dl.add_argument("--superseded-by", default="none")
    p_dl.add_argument("--adr", action="append", default=[])
    p_dl.add_argument("--execution-plan", action="append", default=[])
    p_dl.add_argument("--task-id", default="")
    p_dl.add_argument("--run-id", default="")
    p_dl.add_argument("--latest-json", default="")
    p_dl.add_argument("--output", default="")
    p_dl.set_defaults(func=cmd_new_decision_log)

    # resume-task
    p_rt = sub.add_parser(
        "resume-task",
        help="revalidate live B-route InputSet/readiness/eligibility and build a task-scoped recovery summary (--recommendation-only is strictly zero-write)",
    )
    p_rt.add_argument("--repo-root", default=".")
    p_rt.add_argument("--task-id", default="")
    p_rt.add_argument("--run-id", default="")
    p_rt.add_argument("--latest", default="")
    p_rt.add_argument("--out-json", default="")
    p_rt.add_argument("--out-md", default="")
    p_rt.add_argument("--recommendation-only", action="store_true", help="strictly read-only zero-write compact recommendation")
    p_rt.add_argument("--recommendation-format", default="", choices=["", "kv", "json"])
    p_rt.set_defaults(func=cmd_resume_task)

    # inspect-run
    p_ir = sub.add_parser(
        "inspect-run",
        help="inspect the latest local harness run with read-only live B-route recovery validation (--recommendation-only is strictly zero-write)",
    )
    p_ir.add_argument("--repo-root", default=".")
    p_ir.add_argument("--latest", default="")
    p_ir.add_argument("--kind", default="", choices=["", "pipeline", "local-hard-checks"])
    p_ir.add_argument("--task-id", default="")
    p_ir.add_argument("--run-id", default="")
    p_ir.add_argument("--out-json", default="")
    p_ir.add_argument("--recommendation-only", action="store_true", help="strictly read-only zero-write compact recommendation")
    p_ir.add_argument("--recommendation-format", default="", choices=["", "kv", "json"])
    p_ir.set_defaults(func=cmd_inspect_run)

    # chapter6-route
    p_c6 = sub.add_parser(
        "chapter6-route",
        help="revalidate live B-route InputSet/readiness/obligations/eligibility and route Chapter 6 recovery (--recommendation-only is strictly zero-write)",
    )
    p_c6.add_argument("--repo-root", default=".")
    p_c6.add_argument("--task-id", default="")
    p_c6.add_argument("--run-id", default="")
    p_c6.add_argument("--latest", default="")
    p_c6.add_argument("--record-residual", action="store_true", help="record deferrable findings to docs/technical-debt.md (suppressed with --recommendation-only)")
    p_c6.add_argument("--out-json", default="")
    p_c6.add_argument("--out-md", default="")
    p_c6.add_argument("--recommendation-only", action="store_true", help="strictly read-only zero-write compact route")
    p_c6.add_argument("--recommendation-format", default="", choices=["", "kv", "json"])
    p_c6.set_defaults(func=cmd_chapter6_route)

    # run-single-task-chapter6
    p_ch6 = sub.add_parser(
        "run-single-task-chapter6",
        help="run the Chapter 6 single-task orchestrator with profile-aware defaults",
    )
    p_ch6.add_argument("--task-id", required=True)
    p_ch6.add_argument("--godot-bin", default="")
    p_ch6.add_argument("--delivery-profile", default="")
    p_ch6.add_argument("--security-profile", default="")
    p_ch6.add_argument("--fix-through", default="", choices=["", "P0", "P1", "P2", "P3"])
    p_ch6.add_argument("--out-dir", default="")
    p_ch6.add_argument("--frozen-context", default="")
    p_ch6.add_argument("--impact-report", default="")
    p_ch6.add_argument("--revision", default="")
    p_ch6.add_argument("--binding-evidence", default="")
    p_ch6.add_argument("--milestone-handoff", default="")
    p_ch6.add_argument("--milestone-regression-summary", default="")
    p_ch6.add_argument("--execution-plan-signal", action="append", default=[])
    p_ch6.add_argument("--self-check", action="store_true")
    p_ch6.set_defaults(func=cmd_run_single_task_chapter6)

    p_cap = sub.add_parser(
        "plan-capabilities",
        help="plan Capabilities from post-Chapter-5 readiness or an explicit task-free 3B contract",
    )
    p_cap.add_argument("--stage", required=True, choices=[
        "prepare", "generate", "review", "preview-alignment", "align",
        "apply", "validate-candidate", "verify-selection", "status",
    ])
    p_cap.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[2]))
    p_cap.add_argument("--run-id", required=True)
    p_cap.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
    p_cap.add_argument("--planning-contract", default="")
    p_cap.add_argument("--prepared-ref", default="")
    p_cap.add_argument("--planning-profile", default="")
    p_cap.add_argument("--task-id", action="append", default=[])
    p_cap.add_argument("--allow-unready-draft", action="store_true")
    p_cap.add_argument("--source-manifest", default="logs/ci/task-generation/source-manifest.v1.json")
    p_cap.add_argument("--ledger", default="logs/ci/task-generation/source-blocks.v1.json")
    p_cap.add_argument("--semantics", default="logs/ci/task-generation/semantic-requirements.v1.json")
    p_cap.add_argument("--model-batch-char-budget", type=int, default=None,
                       help="override the Capability planner's source batch size")
    p_cap.add_argument("--candidate-retry-limit", type=int, default=2)
    p_cap.add_argument("--review-retry-limit", type=int, default=1)
    p_cap.add_argument("--candidate-budget-sec", type=int, default=2700)
    p_cap.add_argument("--synthesis-budget-sec", type=int, default=1200)
    p_cap.add_argument("--total-budget-sec", type=int, default=13500)
    p_cap.add_argument("--request-limit", type=int, default=96)
    p_cap.add_argument("--runner", default=str(Path(__file__).resolve().with_name("codex_isolated_model_runner.py")),
        help="isolated runner; defaults to Codex (or configured Plane B alias for explicit 3B)")
    p_cap.add_argument("--allow-paid-api", action="store_true",
        help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)")
    p_cap.add_argument("--timeout-sec", type=int, default=2700)
    p_cap.add_argument("--max-new-dispatches", type=int, default=None)
    p_cap.add_argument("--pause-after-sec", type=float, default=None)
    p_cap.add_argument("--max-workers", type=int, default=None)
    p_cap.add_argument("--alignment-override", default="")
    p_cap.add_argument("--candidate", default="")
    p_cap.add_argument("--confirm", action="store_true")
    p_cap.set_defaults(func=cmd_plan_capabilities)

    p_mvg_plan = sub.add_parser(
        "plan-mvg",
        help="plan from an explicit Capability version or an explicit task-free 3B contract",
    )
    p_mvg_plan.add_argument(
        "--stage",
        required=True,
        choices=["prepare", "generate", "review", "validate", "verify-selection", "apply", "rebind-handoff", "status",
                 "audit", "reopen-plan", "reopen"],
    )
    p_mvg_plan.add_argument("--repo-root", default=".")
    p_mvg_plan.add_argument("--run-id", required=True)
    p_mvg_plan.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
    p_mvg_plan.add_argument("--planning-contract", default="")
    p_mvg_plan.add_argument("--prepared-ref", default="")
    p_mvg_plan.add_argument("--planning-profile", default="")
    p_mvg_plan.add_argument("--candidate", default="")
    p_mvg_plan.add_argument("--capabilities", default="")
    p_mvg_plan.add_argument("--manifest", default="")
    p_mvg_plan.add_argument("--evidence-ref", action="append", default=[])
    p_mvg_plan.add_argument("--task-id", action="append", default=[])
    p_mvg_plan.add_argument("--allow-unready-draft", action="store_true")
    p_mvg_plan.add_argument("--run-invocation-limit", type=int, default=None)
    p_mvg_plan.add_argument("--timeout-sec", type=int, default=1800)
    p_mvg_plan.add_argument("--max-new-dispatches", type=int, default=None)
    p_mvg_plan.add_argument("--pause-after-sec", type=float, default=None)
    p_mvg_plan.add_argument("--max-workers", type=int, default=None)
    p_mvg_plan.add_argument("--llm-backend", default="codex-cli")
    p_mvg_plan.add_argument("--allow-paid-api", action="store_true",
        help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)")
    p_mvg_plan.add_argument("--runner", default=None,
        help="isolated runner; defaults to Codex for explicit 3B (or configured Plane B alias) and OpenAI for legacy review")
    p_mvg_plan.add_argument("--confirm", action="store_true")
    p_mvg_plan.add_argument("--change-plan", default="")
    p_mvg_plan.add_argument("--handoff-out", default="")
    p_mvg_plan.add_argument("--conflict-report", default="")
    p_mvg_plan.add_argument("--conflict-report-sha256", default="")
    p_mvg_plan.add_argument("--audit", default="")
    p_mvg_plan.add_argument("--audit-sha256", default="")
    p_mvg_plan.add_argument("--plan", default="")
    p_mvg_plan.add_argument("--plan-sha256", default="")
    p_mvg_plan.set_defaults(func=cmd_plan_mvg)



    # run-chapter7-ui-wiring
    p_ch7 = sub.add_parser(
        "run-chapter7-ui-wiring",
        help="run the Chapter 7 UI wiring orchestrator with task-triplet collection, GDD validation, and gate-ready outputs",
    )
    p_ch7.add_argument("--repo-root", default=".")
    p_ch7.add_argument("--delivery-profile", default="")
    p_ch7.add_argument("--tasks-json-path", default="")
    p_ch7.add_argument("--tasks-back-path", default="")
    p_ch7.add_argument("--tasks-gameplay-path", default="")
    p_ch7.add_argument("--overlay-root-path", default="")
    p_ch7.add_argument("--ui-gdd-flow-path", default="")
    p_ch7.add_argument("--alignment-audit-path", default="")
    p_ch7.add_argument("--wiring-audit-path", default="")
    p_ch7.add_argument("--chapter7-profile-path", default="")
    p_ch7.add_argument("--repo-label", default="")
    p_ch7.add_argument("--back-story-id", default="")
    p_ch7.add_argument("--gameplay-story-id", default="")
    p_ch7.add_argument("--write-doc", action="store_true")
    p_ch7.add_argument("--create-tasks", action="store_true")
    p_ch7.add_argument("--slice", action="append", default=[])
    p_ch7.add_argument("--flow-id", default="")
    p_ch7.add_argument("--out-json", default="")
    p_ch7.add_argument("--self-check", action="store_true")
    p_ch7.set_defaults(func=cmd_run_chapter7_ui_wiring)

    # apply-chapter7-status-patch
    p_ch7_apply = sub.add_parser(
        "apply-chapter7-status-patch",
        help="apply or dry-run a machine-readable Chapter 7 task-status patch contract",
    )
    p_ch7_apply.add_argument("--patch", required=True)
    p_ch7_apply.add_argument("--repo-root", default="")
    p_ch7_apply.add_argument("--dry-run", action="store_true")
    p_ch7_apply.add_argument("--out-json", default="")
    p_ch7_apply.add_argument("--self-check", action="store_true")
    p_ch7_apply.set_defaults(func=cmd_apply_chapter7_status_patch)

    # run-chapter7-backlog-gap
    p_ch7_gap = sub.add_parser(
        "run-chapter7-backlog-gap",
        help="analyze design/epics vs task triplet before creating new Chapter 7 tasks",
    )
    p_ch7_gap.add_argument("--repo-root", default=".")
    p_ch7_gap.add_argument("--delivery-profile", default="")
    p_ch7_gap.add_argument("--tasks-json-path", default="")
    p_ch7_gap.add_argument("--tasks-back-path", default="")
    p_ch7_gap.add_argument("--tasks-gameplay-path", default="")
    p_ch7_gap.add_argument("--design-doc-path", required=True)
    p_ch7_gap.add_argument("--epics-doc-path", required=True)
    p_ch7_gap.add_argument("--duplicate-audit-path", required=True)
    p_ch7_gap.add_argument("--slice", action="append", default=[])
    p_ch7_gap.add_argument("--flow-id", default="")
    p_ch7_gap.add_argument("--chapter7-profile-path", default="")
    p_ch7_gap.add_argument("--ui-evidence", default="")
    p_ch7_gap.add_argument("--out-json", default="")
    p_ch7_gap.add_argument("--self-check", action="store_true")
    p_ch7_gap.set_defaults(func=cmd_run_chapter7_backlog_gap)

    # run-prototype-tdd
    p_proto = sub.add_parser(
        "run-prototype-tdd",
        help="run a lightweight prototype-lane TDD loop without entering the formal task pipeline",
    )
    p_proto.add_argument("--slug", required=True)
    p_proto.add_argument("--stage", default="red", choices=["red", "green", "refactor"])
    p_proto.add_argument("--expect", default="auto", choices=["auto", "fail", "pass"])
    p_proto.add_argument("--prototype-dir", default="docs/prototypes")
    p_proto.add_argument("--record-path", default="")
    p_proto.add_argument("--skip-record", action="store_true")
    p_proto.add_argument("--owner", default="operator")
    p_proto.add_argument("--related-task-id", action="append", default=[])
    p_proto.add_argument("--hypothesis", default="TODO: describe the prototype hypothesis.")
    p_proto.add_argument("--core-player-fantasy", default="TODO: describe what the player should feel or understand in the first minute.")
    p_proto.add_argument("--minimum-playable-loop", default="TODO: describe the smallest end-to-end loop the player must complete.")
    p_proto.add_argument("--game-feature", default="TODO: describe the gameplay uniqueness.")
    p_proto.add_argument("--core-gameplay-loop", default="TODO: describe the repeated gameplay loop.")
    p_proto.add_argument("--win-fail-conditions", default="TODO: define win and fail conditions.")
    p_proto.add_argument("--game-type-specific-game-type", default="")
    p_proto.add_argument("--game-type-specific-guide-path", default="")
    p_proto.add_argument("--game-type-specific-section", action="append", default=[])
    p_proto.add_argument("--scope-in", action="append", default=[])
    p_proto.add_argument("--scope-out", action="append", default=[])
    p_proto.add_argument("--success-criteria", action="append", default=[])
    p_proto.add_argument("--evidence", action="append", default=[])
    p_proto.add_argument("--next-step", default="Decide discard | archive | promote after the prototype result is clear.")
    p_proto.add_argument("--create-record-only", action="store_true")
    p_proto.add_argument("--dotnet-target", action="append", default=[])
    p_proto.add_argument("--filter", default="")
    p_proto.add_argument("--configuration", default="Debug")
    p_proto.add_argument("--godot-bin", default="")
    p_proto.add_argument("--gdunit-path", action="append", default=[])
    p_proto.add_argument("--timeout-sec", type=int, default=300)
    p_proto.add_argument("--out-dir", default="")
    p_proto.set_defaults(func=cmd_run_prototype_tdd)

    # create-prototype-scene
    p_proto_scene = sub.add_parser(
        "create-prototype-scene",
        help="create a minimal Godot prototype scene scaffold under Game.Godot/Prototypes",
    )
    p_proto_scene.add_argument("--slug", required=True)
    p_proto_scene.add_argument("--scene-root", default="Node2D")
    p_proto_scene.add_argument("--prototype-root", default="Game.Godot/Prototypes")
    p_proto_scene.set_defaults(func=cmd_create_prototype_scene)

    # run-prototype-workflow
    p_proto_workflow = sub.add_parser(
        "run-prototype-workflow",
        help="run the top-level prototype workflow router before promoting exploratory work into formal delivery",
    )
    p_proto_workflow.add_argument("--prototype-file", default="")
    p_proto_workflow.add_argument("--set", action="append", default=[])
    p_proto_workflow.add_argument("--confirm", action="store_true")
    p_proto_workflow.add_argument("--godot-bin", default="")
    p_proto_workflow.add_argument("--stop-after-day", type=int, default=5, choices=[1, 2, 3, 4, 5])
    p_proto_workflow.add_argument("--resume-active", default="")
    p_proto_workflow.add_argument("--score-engine", default="deterministic", choices=["deterministic", "codex", "hybrid"])
    p_proto_workflow.add_argument("--score-timeout-sec", type=int, default=180)
    p_proto_workflow.add_argument("--self-check", action="store_true")
    p_proto_workflow.set_defaults(func=cmd_run_prototype_workflow)

    # detect-project-stage
    p_stage = sub.add_parser("detect-project-stage", help="检测仓库阶段并刷新 project-health 产物")
    p_stage.add_argument("--repo-root", default=".")
    p_stage.set_defaults(func=cmd_detect_project_stage)

    # doctor-project
    p_doctor = sub.add_parser("doctor-project", help="运行仓库 doctor 检查并刷新 project-health 产物")
    p_doctor.add_argument("--repo-root", default=".")
    p_doctor.set_defaults(func=cmd_doctor_project)

    # check-directory-boundaries
    p_boundaries = sub.add_parser(
        "check-directory-boundaries",
        help="运行目录职责边界确定性检查并刷新 project-health 产物",
    )
    p_boundaries.add_argument("--repo-root", default=".")
    p_boundaries.set_defaults(func=cmd_check_directory_boundaries)

    # project-health-scan
    p_scan = sub.add_parser("project-health-scan", help="运行全部 project-health 检查并刷新仪表盘")
    p_scan.add_argument("--repo-root", default=".")
    p_scan.add_argument("--serve", action="store_true")
    p_scan.add_argument("--port", type=int, default=0)
    p_scan.set_defaults(func=cmd_project_health_scan)

    # serve-project-health
    p_srv = sub.add_parser("serve-project-health", help="在 127.0.0.1 启动本地 project-health 仪表盘服务")
    p_srv.add_argument("--repo-root", default=".")
    p_srv.add_argument("--port", type=int, default=0)
    p_srv.set_defaults(func=cmd_serve_project_health)

    p_knowledge = sub.add_parser("init-knowledge-catalog", help="初始化 docs/knowledge 项目资源知识目录")
    p_knowledge.add_argument("--repo-root", default=".")
    p_knowledge.add_argument("--force", action="store_true")
    p_knowledge.add_argument("--validate", action="store_true")
    p_knowledge.set_defaults(func=cmd_init_knowledge_catalog)
    p_links = sub.add_parser("generate-knowledge-links", help="从最新扫描生成 Chapter 6 资源关联")
    p_links.add_argument("--repo-root", default=".")
    p_links.add_argument("--task-id", action="append", dest="task_ids")
    p_links.add_argument("--write-task-refs", action="store_true")
    p_links.set_defaults(func=cmd_generate_knowledge_links)
    p_c6k = sub.add_parser("chapter6-knowledge", help="执行 Chapter 6 资源知识捕获阶段")
    p_c6k.add_argument("--repo-root", default=".")
    p_c6k.add_argument("--task-id", required=True)
    p_c6k.add_argument("--write-task-refs", action="store_true")
    p_c6k.add_argument("--semantic", action="store_true")
    p_c6k.add_argument("--llm-backend", default="codex-cli")
    p_c6k.add_argument("--allow-paid-api", action="store_true",
        help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)")
    p_c6k.set_defaults(func=cmd_chapter6_knowledge)

    p_semantic_publish = sub.add_parser('publish-chapter6-semantics',
                                       help='Preview or explicitly publish reviewed task-local semantic notes')
    p_semantic_publish.add_argument('--repo-root', default='.')
    p_semantic_publish.add_argument('--task-id', required=True)
    p_semantic_publish.add_argument('--candidate-sha256', required=True)
    p_semantic_publish.add_argument('--reviewed-by', required=True)
    p_semantic_publish.add_argument('--review-note', required=True)
    p_semantic_publish.add_argument('--confirm', action='store_true')
    p_semantic_publish.set_defaults(func=cmd_publish_chapter6_semantics)

    p_ch3_guard = sub.add_parser(
        "run-chapter3-guarded",
        help="run a scripted Chapter 3 command with guaranteed start/end Attempt Preview refresh",
    )
    p_ch3_guard.add_argument("--repo-root", default=".")
    p_ch3_guard.add_argument("--trigger-run-id", required=True)
    p_ch3_guard.add_argument(
        "--triplet-status-on-success",
        choices=["passed", "blocked", "unknown"],
        default="unknown",
    )
    p_ch3_guard.add_argument("--write-planning-artifacts", action="store_true")
    p_ch3_guard.add_argument("--publish-if-eligible", action="store_true")
    p_ch3_guard.add_argument("command", nargs=argparse.REMAINDER)
    p_ch3_guard.set_defaults(func=cmd_run_chapter3_guarded)

    p_ch5_guard = sub.add_parser(
        "run-chapter5-guarded",
        help="run a scripted Chapter 5 command with guaranteed start/end Attempt Preview refresh",
    )
    p_ch5_guard.add_argument("--repo-root", default=".")
    p_ch5_guard.add_argument("--trigger-run-id", required=True)
    p_ch5_guard.add_argument("--write-planning-artifacts", action="store_true")
    p_ch5_guard.add_argument("--publish-if-eligible", action="store_true")
    p_ch5_guard.add_argument("command", nargs=argparse.REMAINDER)
    p_ch5_guard.set_defaults(func=cmd_run_chapter5_guarded)

    p_refresh = sub.add_parser(
        "refresh-knowledge",
        help="refresh a registered Chapter 3/5 topology attempt and optional stable/publication state",
    )
    p_refresh.add_argument("--repo-root", default=".")
    p_refresh.add_argument("--source", choices=["chapter3", "chapter5"], required=True)
    p_refresh.add_argument("--trigger-run-id", required=True)
    p_refresh.add_argument(
        "--begin-run",
        action="store_true",
        help="record a Chapter 3/5 run-start attempt before expensive/model-backed work",
    )
    p_refresh.add_argument("--refresh-local", action="store_true")
    p_refresh.add_argument("--write-planning-artifacts", action="store_true")
    p_refresh.add_argument("--publish-if-eligible", action="store_true")
    p_refresh.add_argument("--triplet-status", choices=["passed", "blocked", "unknown"], default="unknown")
    p_refresh.add_argument("--source-manifest", default="logs/ci/task-generation/source-manifest.v1.json")
    p_refresh.add_argument("--ledger", default="logs/ci/task-generation/source-blocks.v1.json")
    p_refresh.add_argument("--semantics", default="logs/ci/task-generation/semantic-requirements.v1.json")
    p_refresh.add_argument("--capabilities", default="logs/ci/task-generation/capabilities.v1.json")
    p_refresh.add_argument("--edges", default="logs/ci/task-generation/topology-edges.v1.json")
    p_refresh.add_argument("--candidates", default="logs/ci/task-generation/task-candidates.enriched.json")
    p_refresh.add_argument("--report", default="logs/ci/task-generation/semantic-conservation-report.json")
    p_refresh.add_argument("--coverage", default="logs/ci/task-generation/coverage-report.json")
    p_refresh.add_argument(
        "--triplet-attestation",
        default="logs/ci/task-generation/triplet-baseline-attestation.json",
    )
    p_refresh.add_argument("--reconciliation", default="logs/ci/chapter5/reconciliation/latest.json")
    p_refresh.add_argument("--readiness", default="logs/ci/chapter5/readiness/latest.json")
    p_refresh.set_defaults(func=cmd_refresh_knowledge)

    from run_mvg_acceptance import main as run_mvg_main, register_arguments

    def cmd_run_mvg_acceptance(args: argparse.Namespace) -> int:
        cmd = build_run_mvg_acceptance_cmd(args)
        return run_mvg_main(cmd[3:])

    p_mvg = sub.add_parser("run-mvg-acceptance", help="Plan or run isolated MVG integration evidence")
    register_arguments(p_mvg)
    p_mvg.set_defaults(func=cmd_run_mvg_acceptance)

    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] == "b-route-adoption":
        sys.dont_write_bytecode = True
        from b_route_adoption import main as adoption_main
        return adoption_main(arguments[1:])
    if arguments and arguments[0] == "b-route-sources":
        sys.dont_write_bytecode = True
        from account_b_route_sources import main as sources_main
        return sources_main(arguments[1:])
    if arguments and arguments[0] == "b-route-preflight":
        sys.dont_write_bytecode = True
        from preflight_b_route_migration import main as preflight_main
        return preflight_main(arguments[1:])
    if arguments and arguments[0] == "b-route-task-preview":
        sys.dont_write_bytecode = True
        from preview_b_route_task_changes import main as task_preview_main
        return task_preview_main(arguments[1:])
    if arguments and arguments[0] == "b-route-task-origin":
        sys.dont_write_bytecode = True
        from resolve_b_route_task_origin import main as task_origin_main
        return task_origin_main(arguments[1:])
    if arguments and arguments[0] == "b-route-input-set":
        sys.dont_write_bytecode = True
        from resolve_b_route_input_set import main as input_set_main
        return input_set_main(arguments[1:])
    if arguments and arguments[0] == "b-route-stage5-obligations":
        sys.dont_write_bytecode = True
        from bind_b_route_stage5_obligations import main as stage5_obligations_main
        return stage5_obligations_main(arguments[1:])
    if arguments and arguments[0] == "b-route-chapter5-readiness":
        sys.dont_write_bytecode = True
        from reconcile_b_route_chapter5_readiness import main as chapter5_readiness_main
        return chapter5_readiness_main(arguments[1:])
    if arguments and arguments[0] == "b-route-chapter6-gate":
        sys.dont_write_bytecode = True
        from check_b_route_chapter6_gate import main as chapter6_gate_main
        return chapter6_gate_main(arguments[1:])
    if arguments and arguments[0] == "b-route-defect-routing":
        sys.dont_write_bytecode = True
        from check_b_route_defect_routing import main as defect_routing_main
        return defect_routing_main(arguments[1:])
    if arguments and arguments[0] == "b-route-chapter7-slice":
        sys.dont_write_bytecode = True
        from check_b_route_chapter7_slice import main as chapter7_slice_main
        return chapter7_slice_main(arguments[1:])
    if arguments and arguments[0] == "b-route-entrypoint-parity":
        sys.dont_write_bytecode = True
        from check_b_route_entrypoint_parity import main as entrypoint_parity_main
        return entrypoint_parity_main(arguments[1:])
    if arguments and arguments[0] == "b-route-impact-closure":
        sys.dont_write_bytecode = True
        from compute_b_route_impact_closure import main as impact_closure_main
        return impact_closure_main(arguments[1:])
    if arguments and arguments[0] == "b-route-verification-scope":
        sys.dont_write_bytecode = True
        from build_b_route_verification_scope import main as verification_scope_main
        return verification_scope_main(arguments[1:])
    if arguments and arguments[0] == "b-route-completion-verdict":
        sys.dont_write_bytecode = True
        from check_b_route_completion_verdict import main as completion_verdict_main
        return completion_verdict_main(arguments[1:])
    if arguments and arguments[0] == "b-route-knowledge-projection":
        sys.dont_write_bytecode = True
        from query_b_route_knowledge_projection import main as knowledge_projection_main
        return knowledge_projection_main(arguments[1:])
    if arguments and arguments[0] == "b-route-planning-page":
        sys.dont_write_bytecode = True
        from query_b_route_planning_page import main as planning_page_main
        return planning_page_main(arguments[1:])
    if arguments and arguments[0] == "b-route-observability":
        sys.dont_write_bytecode = True
        from query_b_route_observability import main as observability_main
        return observability_main(arguments[1:])
    if arguments and arguments[0] == "b-route-consumer-alignment":
        sys.dont_write_bytecode = True
        from audit_b_route_consumer_alignment import main as consumer_alignment_main
        return consumer_alignment_main(arguments[1:])
    if arguments and arguments[0] == "b-route-e2e-matrix":
        sys.dont_write_bytecode = True
        from verify_b_route_e2e_fault_matrix import main as e2e_matrix_main
        return e2e_matrix_main(arguments[1:])
    if arguments and arguments[0] == "b-route-reward-scope":
        sys.dont_write_bytecode = True
        from inventory_b_route_reward_scope import main as reward_scope_main
        return reward_scope_main(arguments[1:])
    if arguments and arguments[0] == "b-route-reward-adoption-verify":
        sys.dont_write_bytecode = True
        from verify_b_route_reward_no_task_adoption import main as reward_adoption_verify_main
        return reward_adoption_verify_main(arguments[1:])
    if arguments and arguments[0] == "b-route-reward-binding-verify":
        sys.dont_write_bytecode = True
        from verify_b_route_reward_incremental_binding import main as reward_binding_verify_main
        return reward_binding_verify_main(arguments[1:])
    if arguments and arguments[0] == "b-route-reward-core-verify":
        sys.dont_write_bytecode = True
        from verify_b_route_reward_core_commands import main as reward_core_verify_main
        return reward_core_verify_main(arguments[1:])
    if arguments and arguments[0] == "b-route-reward-adapter-verify":
        sys.dont_write_bytecode = True
        from verify_b_route_reward_thin_adapter import main as reward_adapter_verify_main
        return reward_adapter_verify_main(arguments[1:])
    if arguments and arguments[0] == "b-route-reward-continue-verify":
        sys.dont_write_bytecode = True
        from verify_b_route_reward_continue_recovery import main as reward_continue_verify_main
        return reward_continue_verify_main(arguments[1:])
    if arguments and arguments[0] == "b-route-reward-dual-path-verify":
        sys.dont_write_bytecode = True
        from verify_b_route_reward_dual_path_evidence import main as reward_dual_path_verify_main
        return reward_dual_path_verify_main(arguments[1:])
    if arguments and arguments[0] == "b-route-default-switch":
        sys.dont_write_bytecode = True
        from verify_b_route_default_switch import switch_main as default_switch_main
        return default_switch_main(arguments[1:])
    if arguments and arguments[0] == "b-route-default-switch-verify":
        sys.dont_write_bytecode = True
        from verify_b_route_default_switch import main as default_switch_verify_main
        return default_switch_verify_main(arguments[1:])
    if arguments and arguments[0] == "b-route-a-exit-gate":
        sys.dont_write_bytecode = True
        from check_b_route_a_exit_gate import main as a_exit_gate_main
        return a_exit_gate_main(arguments[1:])
    if arguments and arguments[0] == "b-route-a-revocation":
        sys.dont_write_bytecode = True
        from revoke_b_route_a_compatibility import main as a_revocation_main
        return a_revocation_main(arguments[1:])
    if arguments and arguments[0] == "b-route-migration-closeout":
        sys.dont_write_bytecode = True
        from verify_b_route_migration_closeout import main as migration_closeout_main
        return migration_closeout_main(arguments[1:])
    parser = build_parser()
    args = parser.parse_args(arguments)
    func = getattr(args, "func", None)
    if func is None:
        parser.print_help()
        return 1
    return func(args)


if __name__ == "__main__":
    sys.exit(main())
