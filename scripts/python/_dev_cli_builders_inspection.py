"""Build B-route projection, observation, and alignment commands."""

from __future__ import annotations


def build_b_route_knowledge_projection_cmd(m, args) -> list[str]:
    for flag in m.KNOWLEDGE_PROJECTION_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError(
                "b-route-knowledge-projection is strictly read-only and rejects "
                "--apply/--write/--commit/--publish/--mutate-tasks/--set-status flags"
            )
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("query_b_route_knowledge_projection.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-knowledge-projection requires nonempty --root")
    cmd += ["--root", str(root)]
    mode = getattr(args, "mode", "main")
    if mode is None or type(mode) is bool or str(mode).strip() not in m.KNOWLEDGE_PROJECTION_MODES:
        raise ValueError("b-route-knowledge-projection requires --mode in " + "|".join(m.KNOWLEDGE_PROJECTION_MODES))
    cmd += ["--mode", str(mode).strip()]
    for attr, flag in (
        ("scope_id", "--scope-id"),
        ("flow_id", "--flow-id"),
        ("capability_id", "--capability-id"),
        ("task_id", "--task-id"),
        ("report", "--report"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            if type(value) is bool or not str(value).strip():
                raise ValueError(f"b-route-knowledge-projection optional {flag} must be a nonempty string")
            cmd += [flag, str(value)]
    return cmd


def build_b_route_planning_page_cmd(m, args) -> list[str]:
    for flag in m.PLANNING_PAGE_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-planning-page rejects draft/allow_unready/gate-bypass/budget-reset/origin flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("query_b_route_planning_page.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-planning-page requires nonempty --root")
    cmd += ["--root", str(root)]
    action = getattr(args, "action", "inspect")
    if action is None or type(action) is bool or str(action).strip() not in m.PLANNING_PAGE_ACTIONS:
        raise ValueError("b-route-planning-page requires --action in " + "|".join(m.PLANNING_PAGE_ACTIONS))
    cmd += ["--action", str(action).strip()]
    mode = getattr(args, "mode", "workspace_preview")
    if mode is None or type(mode) is bool or str(mode).strip() not in m.KNOWLEDGE_PROJECTION_MODES:
        raise ValueError("b-route-planning-page requires --mode in " + "|".join(m.KNOWLEDGE_PROJECTION_MODES))
    cmd += ["--mode", str(mode).strip()]
    if getattr(args, "recommendation_only", None) is True:
        cmd.append("--recommendation-only")
    for attr in m.PLANNING_PAGE_OPTIONAL:
        value = getattr(args, attr, None)
        if value is not None:
            if type(value) is bool or not str(value).strip():
                raise ValueError(f"b-route-planning-page optional --{attr.replace('_', '-')} must be a nonempty string")
            cmd += ["--" + attr.replace("_", "-"), str(value)]
    return cmd


def build_b_route_observability_cmd(m, args) -> list[str]:
    for flag in m.OBSERVABILITY_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-observability is strictly read-only and forbids mutation/publish/refresh flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("query_b_route_observability.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-observability requires nonempty --root")
    cmd += ["--root", str(root)]
    for attr in ("operation_id", "run_id", "scope_id", "flow_id", "stage", "task_id", "baseline_ref", "report"):
        value = getattr(args, attr, None)
        if value is not None:
            if type(value) is bool or not str(value).strip():
                raise ValueError(f"b-route-observability optional --{attr.replace('_', '-')} must be a nonempty string")
            cmd += ["--" + attr.replace("_", "-"), str(value)]
    for attr, flag in (("events_logs", "--events-log"), ("verdict_refs", "--verdict-ref")):
        items = getattr(args, attr, None)
        if items is not None:
            if not isinstance(items, (list, tuple)):
                raise ValueError(f"b-route-observability {flag} must be a list of strings")
            for item in items:
                if type(item) is bool or not str(item).strip():
                    raise ValueError(f"b-route-observability {flag} entries must be nonempty strings")
                cmd += [flag, str(item)]
    return cmd


def build_b_route_consumer_alignment_cmd(m, args) -> list[str]:
    for flag in m.CONSUMER_ALIGNMENT_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-consumer-alignment is strictly read-only and forbids switch/write/publish/refresh flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("audit_b_route_consumer_alignment.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-consumer-alignment requires nonempty --root")
    cmd += ["--root", str(root)]
    if getattr(args, "skip_live_probes", False):
        cmd.append("--skip-live-probes")
    report = getattr(args, "report", None)
    if report is not None:
        if type(report) is bool or not str(report).strip():
            raise ValueError("b-route-consumer-alignment optional --report must be a nonempty string")
        cmd += ["--report", str(report)]
    return cmd


def build_b_route_e2e_matrix_cmd(m, args) -> list[str]:
    for flag in m.E2E_MATRIX_FORBIDDEN_FLAGS:
        if getattr(args, flag, False):
            raise ValueError("b-route-e2e-matrix is strictly read-only and forbids switch/write/publish/refresh flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("verify_b_route_e2e_fault_matrix.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or type(root) is bool or not str(root).strip():
        raise ValueError("b-route-e2e-matrix requires nonempty --root")
    cmd += ["--root", str(root)]
    if getattr(args, "skip_fault_harness", False):
        cmd.append("--skip-fault-harness")
    report = getattr(args, "report", None)
    if report is not None:
        if type(report) is bool or not str(report).strip():
            raise ValueError("b-route-e2e-matrix optional --report must be a nonempty string")
        cmd += ["--report", str(report)]
    return cmd
