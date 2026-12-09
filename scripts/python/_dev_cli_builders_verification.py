"""Build B-route verification and completion commands."""

from __future__ import annotations


def build_b_route_entrypoint_parity_cmd(m, args) -> list[str]:
    if getattr(args, "write", False) or getattr(args, "apply", False):
        raise ValueError("b-route-entrypoint-parity is strictly read-only and rejects write/apply flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("check_b_route_entrypoint_parity.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or not str(root).strip():
        raise ValueError("b-route-entrypoint-parity requires nonempty --root")
    cmd += ["--root", str(root)]
    task_ids = list(getattr(args, "task_id", None) or [])
    epic3_handoff = bool(getattr(args, "epic3_handoff", False))
    if not task_ids and not epic3_handoff:
        raise ValueError("b-route-entrypoint-parity requires at least one --task-id or --epic3-handoff")
    for tid in task_ids:
        if not str(tid).strip():
            raise ValueError("b-route-entrypoint-parity --task-id entries must be nonempty")
        cmd += ["--task-id", str(tid)]
    if epic3_handoff:
        cmd.append("--epic3-handoff")
    for attr, flag in (
        ("operation", "--operation"),
        ("report", "--report"),
        ("handoff_report", "--handoff-report"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            if not str(value).strip():
                raise ValueError(f"b-route-entrypoint-parity optional {flag} must be nonempty when provided")
            cmd += [flag, str(value)]
    return cmd


def build_b_route_impact_closure_cmd(m, args) -> list[str]:
    for flag in m.IMPACT_CLOSURE_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError(
                "b-route-impact-closure is strictly read-only and rejects --apply/--write/--commit/--mutate-tasks flags"
            )
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("compute_b_route_impact_closure.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-impact-closure requires nonempty --root")
    cmd += ["--root", str(root)]
    change_roots = list(getattr(args, "change_root", None) or [])
    proof = getattr(args, "revalidate_proof", None)
    if not change_roots and proof is None:
        raise ValueError("b-route-impact-closure requires at least one --change-root or --revalidate-proof")
    if change_roots and proof is not None:
        raise ValueError("b-route-impact-closure accepts either --change-root or --revalidate-proof, not both")
    for attr, flag in (("change_root", "--change-root"), ("plan_id", "--plan-id"), ("manifest", "--manifest")):
        for value in list(getattr(args, attr, None) or []):
            if type(value) is bool:
                raise ValueError(f"b-route-impact-closure {flag} entries must be strings, not booleans")
            if not str(value).strip():
                raise ValueError(f"b-route-impact-closure {flag} entries must be nonempty")
            cmd += [flag, str(value)]
    for attr, flag in (
        ("revalidate_proof", "--revalidate-proof"),
        ("operation", "--operation"),
        ("report", "--report"),
        ("events_log", "--events-log"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            if type(value) is bool:
                raise ValueError(f"b-route-impact-closure optional {flag} must be a string, not a boolean")
            if not str(value).strip():
                raise ValueError(f"b-route-impact-closure optional {flag} must be nonempty when provided")
            cmd += [flag, str(value)]
    return cmd


def build_b_route_verification_scope_cmd(m, args) -> list[str]:
    for flag in m.VERIFICATION_SCOPE_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError(
                "b-route-verification-scope is strictly read-only and rejects --apply/--write/--commit/--mutate-tasks flags"
            )
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("build_b_route_verification_scope.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-verification-scope requires nonempty --root")
    cmd += ["--root", str(root)]
    for attr, flag in (("change_root", "--change-root"), ("task_id", "--task-id"), ("plan_id", "--plan-id"),
                       ("flow_id", "--flow-id"), ("manifest", "--manifest"),
                       ("cumulative_manifest", "--cumulative-manifest")):
        for value in list(getattr(args, attr, None) or []):
            if type(value) is bool:
                raise ValueError(f"b-route-verification-scope {flag} entries must be strings, not booleans")
            if not str(value).strip():
                raise ValueError(f"b-route-verification-scope {flag} entries must be nonempty")
            cmd += [flag, str(value)]
    for attr, flag in (
        ("impact_proof", "--impact-proof"),
        ("scope_delta", "--scope-delta"),
        ("validate_scope", "--validate-scope"),
        ("revalidate_scope", "--revalidate-scope"),
        ("prior_conclusions", "--prior-conclusions"),
        ("operation", "--operation"),
        ("report", "--report"),
        ("events_log", "--events-log"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            if type(value) is bool:
                raise ValueError(f"b-route-verification-scope optional {flag} must be a string, not a boolean")
            if not str(value).strip():
                raise ValueError(f"b-route-verification-scope optional {flag} must be nonempty when provided")
            cmd += [flag, str(value)]
    return cmd


def build_run_mvg_acceptance_cmd(m, args) -> list[str]:
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("run_mvg_acceptance.py")),
    ]
    if getattr(args, "root", None):
        cmd += ["--root", str(args.root)]
    cmd += [
        "--manifest", str(getattr(args, "manifest", "docs/testing/mvg/m1-critical.json")),
        "--mode", str(getattr(args, "mode", "plan")),
        "--snapshot", str(getattr(args, "snapshot", "workspace")),
        "--revision", str(getattr(args, "revision", "HEAD")),
    ]
    if getattr(args, "base", ""):
        cmd += ["--base", str(args.base)]
    if getattr(args, "godot_bin", ""):
        cmd += ["--godot-bin", str(args.godot_bin)]
    if getattr(args, "dotnet_bin", ""):
        cmd += ["--dotnet-bin", str(args.dotnet_bin)]
    if getattr(args, "timeout_sec", None) is not None:
        cmd += ["--timeout-sec", str(args.timeout_sec)]
    if getattr(args, "challenge_input", False):
        cmd.append("--challenge-input")
    if getattr(args, "verification_scope", ""):
        cmd += ["--verification-scope", str(args.verification_scope)]
    if getattr(args, "execution_strategy", ""):
        cmd += ["--execution-strategy", str(args.execution_strategy)]
    if getattr(args, "protocol_fixture", False):
        cmd.append("--protocol-fixture")
    if getattr(args, "stop_on_deterministic_failure", True) is False:
        cmd.append("--no-stop-on-deterministic-failure")
    for prior in getattr(args, "reuse_evidence_from", None) or []:
        if prior is not None:
            cmd += ["--reuse-evidence-from", str(prior)]
    if getattr(args, "reuse_build_from", None) is not None:
        cmd += ["--reuse-build-from", str(args.reuse_build_from)]
    if getattr(args, "events_log", None) is not None:
        cmd += ["--events-log", str(args.events_log)]
    return cmd


def build_b_route_completion_verdict_cmd(m, args) -> list[str]:
    for flag in m.COMPLETION_VERDICT_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError(
                "b-route-completion-verdict is strictly read-only and rejects "
                "--apply/--write/--commit/--mutate-tasks/--publish/--set-status flags"
            )
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("check_b_route_completion_verdict.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-completion-verdict requires nonempty --root")
    cmd += ["--root", str(root)]
    level = getattr(args, "level", None)
    if level is None or type(level) is bool or str(level).strip() not in {"task", "flow", "milestone", "non_flow"}:
        raise ValueError("b-route-completion-verdict requires --level in {task, flow, milestone, non_flow}")
    cmd += ["--level", str(level).strip()]
    for value in list(getattr(args, "receipt", None) or []):
        if type(value) is bool or not str(value).strip():
            raise ValueError("b-route-completion-verdict --receipt entries must be nonempty strings")
        cmd += ["--receipt", str(value)]
    for attr, flag in (
        ("task_id", "--task-id"),
        ("flow_id", "--flow-id"),
        ("manifest", "--manifest"),
        ("verification_scope", "--verification-scope"),
        ("chapter7_slice_report", "--chapter7-slice-report"),
        ("manual_signoff", "--manual-signoff"),
        ("milestone_handoff", "--milestone-handoff"),
        ("operation", "--operation"),
        ("report", "--report"),
        ("events_log", "--events-log"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            if type(value) is bool or not str(value).strip():
                raise ValueError(f"b-route-completion-verdict optional {flag} must be a nonempty string")
            cmd += [flag, str(value)]
    return cmd
