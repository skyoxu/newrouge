"""Apply task governance and choose the requested acceptance mode."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace


def main(m) -> int:
    args = m.build_parser().parse_args()
    if bool(getattr(args, "self_check", False)):
        return m._run_self_check(args)

    # CI guardrail: some test fixtures may stage example taskmaster triplets into .taskmaster/tasks.
    # Ensure acceptance-check reads the committed task triplet instead of fixture payloads.
    m._restore_task_triplet_from_head_if_needed()

    triplet = _resolve_governed_triplet(m, args)
    if triplet is None:
        return 2
    inputs = _prepare_invocation(m, args, triplet)
    if inputs is None:
        return 2
    if bool(getattr(args, "dry_run_plan", False)):
        return m._plan._dry_plan(m, args, triplet, inputs)
    return m._execute.run(m, args, triplet, inputs)


def _resolve_governed_triplet(m, args):
    task_id = m.parse_task_id(args.task_id)

    import sys

    python_scripts_dir = str(Path(m.__file__).resolve().parents[1] / "python")
    if python_scripts_dir not in sys.path:
        sys.path.insert(0, python_scripts_dir)
    import _b_route_chapter6_gate as _ch6_gate

    if task_id is not None:
        raw_tid = str(task_id).split(".", 1)[0].strip()
        if _ch6_gate.STRICT_TASK_ID_RE.fullmatch(raw_tid) is None:
            print("[sc-acceptance-check] ERROR: --task-id must be an ASCII positive integer.")
            return None
        gate_res = _ch6_gate.enforce_internal_script_gate(
            m.repo_root(),
            raw_tid,
            consumer="sc_acceptance_check",
        )
        if not gate_res.get("ok"):
            print(_ch6_gate.format_gate_block_message("sc-acceptance-check", gate_res))
            return None

    try:
        triplet = m.resolve_triplet(task_id=task_id)
    except Exception as exc:  # noqa: BLE001
        print(f"[sc-acceptance-check] ERROR: failed to resolve task: {exc}")
        return None

    if task_id is None:
        gate_res = _ch6_gate.enforce_internal_script_gate(
            m.repo_root(),
            str(triplet.task_id),
            consumer="sc_acceptance_check",
        )
        if not gate_res.get("ok"):
            print(_ch6_gate.format_gate_block_message("sc-acceptance-check", gate_res))
            return None
    return triplet


def _prepare_invocation(m, args, triplet):
    out_dir = m.ci_dir(f"sc-acceptance-check-task-{triplet.task_id}") if bool(args.out_per_task) else m.ci_dir("sc-acceptance-check")
    only_steps = m.parse_only_steps(args.only)
    subtasks_mode = m.normalize_subtasks_mode(args.subtasks_coverage)

    candidate_revision = str(getattr(args, "candidate_revision", None) or m.os.environ.get("SC_ACCEPTANCE_CANDIDATE_REVISION") or "").strip()
    if not candidate_revision:
        status_probe = m.subprocess.run(
            ["git", "status", "--porcelain"], cwd=m.repo_root(), text=True, capture_output=True, check=False
        )
        if status_probe.returncode == 0 and not status_probe.stdout.strip():
            revision_probe = m.subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=m.repo_root(), text=True, capture_output=True, check=False
            )
            if revision_probe.returncode == 0:
                candidate_revision = revision_probe.stdout.strip()
    verification_surface_report = m.validate_acceptance_verification(
        triplet=triplet,
        root=m.repo_root(),
        expected_revision=candidate_revision,
    )
    force_headless_for_task1 = bool(args.require_headless_e2e) and int(triplet.task_id) == 1
    has_gd_refs = m.task_requires_headless_e2e(triplet) or force_headless_for_task1
    needs_env_preflight = m.task_requires_env_evidence_preflight(triplet)
    require_headless_e2e = bool(args.require_headless_e2e) and has_gd_refs
    require_executed_refs = bool(args.require_executed_refs) or (
        m.is_enabled(only_steps, "tests") and m.requires_task_local_execution_evidence(triplet)
    )

    security_profile, security_modes = m.resolve_security_modes(args)
    audit_evidence_mode = security_modes["audit_evidence"]
    perf_p95_ms = m.compute_perf_p95_ms(perf_p95_ms=args.perf_p95_ms, require_perf=bool(args.require_perf))

    arg_errors = m.validate_arg_conflicts(
        only_steps=only_steps,
        subtasks_mode=subtasks_mode,
        require_headless_e2e=bool(args.require_headless_e2e),
        require_executed_refs=require_executed_refs,
        audit_evidence_mode=audit_evidence_mode,
    )
    if arg_errors:
        for e in arg_errors:
            print(f"[sc-acceptance-check] ERROR: {e}")
        return None

    run_id = str(getattr(args, "run_id", None) or m.os.environ.get("SC_ACCEPTANCE_RUN_ID") or "").strip() or m.uuid.uuid4().hex
    m.os.environ["SC_ACCEPTANCE_RUN_ID"] = run_id
    m.os.environ["SC_TEST_RUN_ID"] = run_id
    godot_bin = args.godot_bin or m.os.environ.get("GODOT_BIN")
    return SimpleNamespace(out_dir=out_dir, only_steps=only_steps, subtasks_mode=subtasks_mode, candidate_revision=candidate_revision, verification_surface_report=verification_surface_report, has_gd_refs=has_gd_refs, needs_env_preflight=needs_env_preflight, require_headless_e2e=require_headless_e2e, require_executed_refs=require_executed_refs, security_profile=security_profile, security_modes=security_modes, audit_evidence_mode=audit_evidence_mode, perf_p95_ms=perf_p95_ms, arg_errors=arg_errors, run_id=run_id, godot_bin=godot_bin)
