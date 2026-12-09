"""Build B-route reward verification commands."""

from __future__ import annotations


def build_b_route_reward_scope_cmd(m, args) -> list[str]:
    for flag in m.REWARD_SCOPE_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-reward-scope is strictly read-only and forbids mutation/switch/write flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("inventory_b_route_reward_scope.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-reward-scope requires nonempty --root")
    cmd += ["--root", str(root)]
    if getattr(args, "verify_committed", False):
        cmd.append("--verify-committed")
    baseline = getattr(args, "baseline", None)
    if baseline is not None:
        if type(baseline) is bool or not str(baseline).strip():
            raise ValueError("b-route-reward-scope optional --baseline must be a nonempty string")
        cmd += ["--baseline", str(baseline)]
    proposal = getattr(args, "proposal", None)
    if proposal is not None:
        if type(proposal) is bool or not str(proposal).strip():
            raise ValueError("b-route-reward-scope optional --proposal must be a nonempty string")
        cmd += ["--proposal", str(proposal)]
    report = getattr(args, "report", None)
    if report is not None:
        if type(report) is bool or not str(report).strip():
            raise ValueError("b-route-reward-scope optional --report must be a nonempty string")
        cmd += ["--report", str(report)]
    return cmd


def build_b_route_reward_adoption_verify_cmd(m, args) -> list[str]:
    for flag in m.REWARD_ADOPTION_VERIFY_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-reward-adoption-verify is strictly read-only and forbids mutation/switch/draft flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("verify_b_route_reward_no_task_adoption.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-reward-adoption-verify requires nonempty --root")
    cmd += ["--root", str(root)]
    operation_id = getattr(args, "operation_id", None)
    if operation_id is not None:
        if type(operation_id) is bool or not str(operation_id).strip():
            raise ValueError("b-route-reward-adoption-verify optional --operation-id must be a nonempty string")
        cmd += ["--operation-id", str(operation_id)]
    plan_id = getattr(args, "plan_id", None)
    if plan_id is not None:
        if type(plan_id) is bool or not str(plan_id).strip():
            raise ValueError("b-route-reward-adoption-verify optional --plan-id must be a nonempty string")
        cmd += ["--plan-id", str(plan_id)]
    if getattr(args, "strict_pre_3c", False):
        cmd.append("--strict-pre-3c")
    if getattr(args, "skip_contract_probes", False):
        cmd.append("--skip-contract-probes")
    report = getattr(args, "report", None)
    if report is not None:
        if type(report) is bool or not str(report).strip():
            raise ValueError("b-route-reward-adoption-verify optional --report must be a nonempty string")
        cmd += ["--report", str(report)]
    return cmd


def build_b_route_reward_binding_verify_cmd(m, args) -> list[str]:
    for flag in m.REWARD_BINDING_VERIFY_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-reward-binding-verify is strictly read-only and forbids mutation/switch/draft flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("verify_b_route_reward_incremental_binding.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-reward-binding-verify requires nonempty --root")
    cmd += ["--root", str(root)]
    for attr_name, flag_name in (
        ("plan_id", "--plan-id"),
        ("adoption_operation_id", "--adoption-operation-id"),
        ("compile_operation_id", "--compile-operation-id"),
        ("chapter4_operation_id", "--chapter4-operation-id"),
        ("stage5_operation_id", "--stage5-operation-id"),
    ):
        val = getattr(args, attr_name, None)
        if val is not None:
            if type(val) is bool or not str(val).strip():
                raise ValueError(f"b-route-reward-binding-verify optional {flag_name} must be a nonempty string")
            cmd += [flag_name, str(val)]
    if getattr(args, "skip_contract_probes", False):
        cmd.append("--skip-contract-probes")
    report = getattr(args, "report", None)
    if report is not None:
        if type(report) is bool or not str(report).strip():
            raise ValueError("b-route-reward-binding-verify optional --report must be a nonempty string")
        cmd += ["--report", str(report)]
    return cmd


def build_b_route_reward_core_verify_cmd(m, args) -> list[str]:
    for flag in m.REWARD_CORE_VERIFY_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-reward-core-verify is strictly read-only and forbids mutation/switch/draft flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("verify_b_route_reward_core_commands.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-reward-core-verify requires nonempty --root")
    cmd += ["--root", str(root)]
    for attr_name, flag_name in (
        ("plan_id", "--plan-id"),
        ("dotnet_summary", "--dotnet-summary"),
    ):
        val = getattr(args, attr_name, None)
        if val is not None:
            if type(val) is bool or not str(val).strip():
                raise ValueError(f"b-route-reward-core-verify optional {flag_name} must be a nonempty string")
            cmd += [flag_name, str(val)]
    if getattr(args, "skip_contract_probes", False):
        cmd.append("--skip-contract-probes")
    report = getattr(args, "report", None)
    if report is not None:
        if type(report) is bool or not str(report).strip():
            raise ValueError("b-route-reward-core-verify optional --report must be a nonempty string")
        cmd += ["--report", str(report)]
    return cmd


def build_b_route_reward_adapter_verify_cmd(m, args) -> list[str]:
    for flag in m.REWARD_ADAPTER_VERIFY_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-reward-adapter-verify is strictly read-only and forbids mutation/switch/draft flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("verify_b_route_reward_thin_adapter.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-reward-adapter-verify requires nonempty --root")
    cmd += ["--root", str(root)]
    for attr_name, flag_name in (
        ("plan_id", "--plan-id"),
        ("gdunit_report", "--gdunit-report"),
        ("chapter7_report", "--chapter7-report"),
    ):
        val = getattr(args, attr_name, None)
        if val is not None:
            if type(val) is bool or not str(val).strip():
                raise ValueError(f"b-route-reward-adapter-verify optional {flag_name} must be a nonempty string")
            cmd += [flag_name, str(val)]
    if getattr(args, "skip_contract_probes", False):
        cmd.append("--skip-contract-probes")
    report = getattr(args, "report", None)
    if report is not None:
        if type(report) is bool or not str(report).strip():
            raise ValueError("b-route-reward-adapter-verify optional --report must be a nonempty string")
        cmd += ["--report", str(report)]
    return cmd


def build_b_route_reward_continue_verify_cmd(m, args) -> list[str]:
    for flag in m.REWARD_CONTINUE_VERIFY_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-reward-continue-verify is strictly read-only and forbids mutation/switch/draft flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("verify_b_route_reward_continue_recovery.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-reward-continue-verify requires nonempty --root")
    cmd += ["--root", str(root)]
    for attr_name, flag_name in (
        ("plan_id", "--plan-id"),
        ("xunit_report", "--xunit-report"),
        ("gdunit_report", "--gdunit-report"),
    ):
        val = getattr(args, attr_name, None)
        if val is not None:
            if type(val) is bool or not str(val).strip():
                raise ValueError(f"b-route-reward-continue-verify optional {flag_name} must be a nonempty string")
            cmd += [flag_name, str(val)]
    if getattr(args, "skip_contract_probes", False):
        cmd.append("--skip-contract-probes")
    report = getattr(args, "report", None)
    if report is not None:
        if type(report) is bool or not str(report).strip():
            raise ValueError("b-route-reward-continue-verify optional --report must be a nonempty string")
        cmd += ["--report", str(report)]
    return cmd
