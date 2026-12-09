"""Build B-route reward evidence and governed transition commands."""

from __future__ import annotations


def build_verify_b_route_reward_dual_path_evidence_cmd(m, args) -> list[str]:
    for flag in m.REWARD_DUAL_PATH_VERIFY_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-reward-dual-path-verify is strictly read-only and forbids mutation/switch/draft/skip flags")
    for attr_name, attr_val in vars(args).items():
        if attr_name.startswith("skip_") and attr_val:
            raise ValueError(f"b-route-reward-dual-path-verify is strictly read-only and forbids skip flag: {attr_name}")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("verify_b_route_reward_dual_path_evidence.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-reward-dual-path-verify requires nonempty --root")
    cmd += ["--root", str(root)]
    for attr_name, flag_name in (
        ("plan_id", "--plan-id"),
        ("evidence", "--evidence"),
        ("scope_report", "--scope-report"),
    ):
        val = getattr(args, attr_name, None)
        if val is not None:
            if type(val) is bool or not str(val).strip():
                raise ValueError(f"b-route-reward-dual-path-verify optional {flag_name} must be a nonempty string")
            cmd += [flag_name, str(val)]
    receipts = getattr(args, "receipt", None) or []
    if isinstance(receipts, str):
        receipts = [receipts]
    for rec in receipts:
        if type(rec) is bool or not str(rec).strip():
            raise ValueError("b-route-reward-dual-path-verify optional --receipt must be a nonempty string")
        cmd += ["--receipt", str(rec)]
    report = getattr(args, "report", None)
    if report is not None:
        if type(report) is bool or not str(report).strip():
            raise ValueError("b-route-reward-dual-path-verify optional --report must be a nonempty string")
        cmd += ["--report", str(report)]
    return cmd


def build_verify_b_route_default_switch_cmd(m, args) -> list[str]:
    for flag in m.DEFAULT_SWITCH_VERIFY_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-default-switch-verify is strictly read-only and forbids mutation/switch/retire/draft/skip flags")
    for attr_name in vars(args):
        if attr_name.startswith("skip_"):
            raise ValueError(f"b-route-default-switch-verify is strictly read-only and forbids skip flag: {attr_name}")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("verify_b_route_default_switch.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-default-switch-verify requires nonempty --root")
    cmd += ["--root", str(root)]
    for attr_name, flag_name in (("record", "--record"), ("report", "--report")):
        val = getattr(args, attr_name, None)
        if val is not None:
            if type(val) is bool or not str(val).strip():
                raise ValueError(f"b-route-default-switch-verify optional {flag_name} must be a nonempty string")
            cmd += [flag_name, str(val)]
    return cmd


def build_b_route_default_switch_cmd(m, args) -> list[str]:
    for flag in ("retire_a", "mutate_tasks", "write_tasks", "refresh_knowledge", "set_status", "create_tasks", "create_readiness", "draft", "allow_unready"):
        if getattr(args, flag, False):
            raise ValueError(f"b-route-default-switch forbids flag: {flag}")
    for attr_name in vars(args):
        if attr_name.startswith("skip_"):
            raise ValueError(f"b-route-default-switch forbids skip flag: {attr_name}")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("verify_b_route_default_switch.py")),
        "--command-mode",
        "switch",
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-default-switch requires nonempty --root")
    cmd += ["--root", str(root)]
    stage = getattr(args, "stage", "inspect")
    if stage not in ("inspect", "rehearsal", "switch", "apply"):
        raise ValueError("b-route-default-switch --stage must be inspect, rehearsal, switch, or apply")
    cmd += ["--stage", str(stage)]
    for attr_name, flag_name in (
        ("operation_id", "--operation-id"),
        ("rehearsal_log", "--rehearsal-log"),
        ("report", "--report"),
    ):
        val = getattr(args, attr_name, None)
        if val is not None:
            if type(val) is bool or not str(val).strip():
                raise ValueError(f"b-route-default-switch optional {flag_name} must be a nonempty string")
            cmd += [flag_name, str(val)]
    return cmd


def build_b_route_a_exit_gate_cmd(m, args) -> list[str]:
    for flag in m.A_EXIT_GATE_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError(f"b-route-a-exit-gate is strictly read-only and forbids flag: {flag}")
    for attr_name in vars(args):
        if attr_name.startswith("skip_"):
            raise ValueError(f"b-route-a-exit-gate is strictly read-only and forbids skip flag: {attr_name}")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("check_b_route_a_exit_gate.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-a-exit-gate requires nonempty --root")
    cmd += ["--root", str(root)]
    for attr_name, flag_name in (("reconsume", "--reconsume"), ("report", "--report")):
        val = getattr(args, attr_name, None)
        if val is not None:
            if type(val) is bool or not str(val).strip():
                raise ValueError(f"b-route-a-exit-gate optional {flag_name} must be a nonempty string")
            cmd += [flag_name, str(val)]
    if getattr(args, "require_scope_leases", False):
        cmd.append("--require-scope-leases")
    if getattr(args, "require_allowed", False):
        cmd.append("--require-allowed")
    return cmd


def build_b_route_a_revocation_cmd(m, args) -> list[str]:
    for flag in m.A_REVOCATION_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError(f"b-route-a-revocation forbids flag: {flag}")
    for attr_name in vars(args):
        if attr_name.startswith("skip_"):
            raise ValueError(f"b-route-a-revocation forbids skip flag: {attr_name}")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("revoke_b_route_a_compatibility.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-a-revocation requires nonempty --root")
    cmd += ["--root", str(root)]
    mode_flags = (
        ("inspect", "--inspect"),
        ("verify_bounded_block", "--verify-bounded-block"),
        ("verify_readiness", "--verify-readiness"),
        ("completion_check", "--completion-check"),
        ("apply", "--apply"),
        ("compensate", "--compensate"),
        ("recover", "--recover"),
        ("recover_inspect", "--recover-inspect"),
    )
    chosen_modes = [flag for attr, flag in mode_flags if getattr(args, attr, False)]
    if len(chosen_modes) > 1:
        raise ValueError(f"b-route-a-revocation accepts at most one mode flag, got: {chosen_modes}")
    cmd += chosen_modes
    for attr_name, flag_name in (
        ("operation_id", "--operation-id"),
        ("prior_eligibility", "--prior-eligibility"),
        ("compensates_operation_id", "--compensates-operation-id"),
        ("report", "--report"),
    ):
        val = getattr(args, attr_name, None)
        if val is not None:
            if type(val) is bool or not str(val).strip():
                raise ValueError(f"b-route-a-revocation optional {flag_name} must be a nonempty string")
            cmd += [flag_name, str(val)]
    if getattr(args, "require_scope_leases", False):
        cmd.append("--require-scope-leases")
    if getattr(args, "require_complete", False):
        cmd.append("--require-complete")
    return cmd


def build_b_route_migration_closeout_cmd(m, args) -> list[str]:
    for flag in m.MIGRATION_CLOSEOUT_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError(f"b-route-migration-closeout forbids flag: {flag}")
    for attr_name in vars(args):
        if attr_name.startswith("skip_"):
            raise ValueError(f"b-route-migration-closeout forbids skip flag: {attr_name}")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("verify_b_route_migration_closeout.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-migration-closeout requires nonempty --root")
    cmd += ["--root", str(root)]
    if getattr(args, "verify_committed", False):
        cmd.append("--verify-committed")
    if getattr(args, "no_isolated_probes", False) or getattr(args, "fast", False):
        cmd.append("--no-isolated-probes")
    if getattr(args, "write_summary", False):
        cmd.append("--write-summary")
    report = getattr(args, "report", None)
    if report is not None:
        if type(report) is bool or not str(report).strip():
            raise ValueError("b-route-migration-closeout optional --report must be a nonempty string")
        cmd += ["--report", str(report)]
    return cmd
