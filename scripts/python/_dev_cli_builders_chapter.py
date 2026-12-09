"""Build B-route task resolution and chapter commands."""

from __future__ import annotations


def build_b_route_task_preview_cmd(m, args) -> list[str]:
    if getattr(args, "write", False) or getattr(args, "apply", False):
        raise ValueError("b-route-task-preview is strictly read-only and rejects write/apply flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("preview_b_route_task_changes.py")),
    ]
    for attr, flag in (
        ("root", "--root"),
        ("plan_id", "--plan-id"),
        ("run_id", "--run-id"),
        ("audit_ref", "--audit-ref"),
        ("scope_id", "--scope-id"),
    ):
        value = getattr(args, attr, None)
        if value is None or not str(value).strip():
            raise ValueError(f"b-route-task-preview requires nonempty {flag}")
        cmd += [flag, str(value)]
    for attr, flag in (
        ("protection_ref", "--protection-ref"),
        ("manifest", "--manifest"),
        ("change_intents", "--change-intents"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            if not str(value).strip():
                raise ValueError(f"b-route-task-preview optional {flag} must be nonempty when provided")
            cmd += [flag, str(value)]
    return cmd


def build_b_route_task_compile_cmd(m, args) -> list[str]:
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("compile_b_route_tasks.py")),
    ]
    for attr, flag in (
        ("root", "--root"),
        ("stage", "--stage"),
        ("operation_id", "--operation-id"),
    ):
        value = getattr(args, attr, None)
        if value is None or not str(value).strip():
            raise ValueError(f"b-route-task-compile requires nonempty {flag}")
        cmd += [flag, str(value)]
    request = getattr(args, "request", None)
    if request is not None:
        if not str(request).strip():
            raise ValueError("b-route-task-compile --request must be nonempty when provided")
        cmd += ["--request", str(request)]
    return cmd


def build_b_route_task_origin_cmd(m, args) -> list[str]:
    if getattr(args, "write", False) or getattr(args, "apply", False):
        raise ValueError("b-route-task-origin is strictly read-only and rejects write/apply flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("resolve_b_route_task_origin.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or not str(root).strip():
        raise ValueError("b-route-task-origin requires nonempty --root")
    cmd += ["--root", str(root)]
    task_id = getattr(args, "task_id", None)
    if task_id is None or not str(task_id).strip():
        raise ValueError("b-route-task-origin requires nonempty --task-id")
    cmd += ["--task-id", str(task_id)]
    for attr, flag in (("operation", "--operation"), ("report", "--report")):
        value = getattr(args, attr, None)
        if value is not None:
            if not str(value).strip():
                raise ValueError(f"b-route-task-origin optional {flag} must be nonempty when provided")
            cmd += [flag, str(value)]
    return cmd


def build_b_route_chapter4_binding_cmd(m, args) -> list[str]:
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("refine_b_route_chapter4_binding.py")),
    ]
    for attr, flag in (
        ("root", "--root"),
        ("stage", "--stage"),
        ("operation_id", "--operation-id"),
    ):
        value = getattr(args, attr, None)
        if value is None or not str(value).strip():
            raise ValueError(f"b-route-chapter4-binding requires nonempty {flag}")
        cmd += [flag, str(value)]
    request = getattr(args, "request", None)
    if request is not None:
        if not str(request).strip():
            raise ValueError("b-route-chapter4-binding --request must be nonempty when provided")
        cmd += ["--request", str(request)]
    return cmd


def build_b_route_input_set_cmd(m, args) -> list[str]:
    if getattr(args, "write", False) or getattr(args, "apply", False):
        raise ValueError("b-route-input-set is strictly read-only and rejects write/apply flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("resolve_b_route_input_set.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or not str(root).strip():
        raise ValueError("b-route-input-set requires nonempty --root")
    cmd += ["--root", str(root)]
    task_id = getattr(args, "task_id", None)
    if task_id is None or not str(task_id).strip():
        raise ValueError("b-route-input-set requires nonempty --task-id")
    cmd += ["--task-id", str(task_id)]
    for attr, flag in (
        ("operation", "--operation"),
        ("candidate_binding", "--candidate-binding"),
        ("baseline", "--baseline"),
        ("lock_mode", "--lock-mode"),
        ("report", "--report"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            if not str(value).strip():
                raise ValueError(f"b-route-input-set optional {flag} must be nonempty when provided")
            cmd += [flag, str(value)]
    max_attempts = getattr(args, "max_attempts", None)
    if max_attempts is not None:
        cmd += ["--max-attempts", str(max_attempts)]
    return cmd


def build_b_route_stage5_obligations_cmd(m, args) -> list[str]:
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("bind_b_route_stage5_obligations.py")),
    ]
    for attr, flag in (
        ("root", "--root"),
        ("stage", "--stage"),
        ("operation_id", "--operation-id"),
    ):
        value = getattr(args, attr, None)
        if value is None or not str(value).strip():
            raise ValueError(f"b-route-stage5-obligations requires nonempty {flag}")
        cmd += [flag, str(value)]
    request = getattr(args, "request", None)
    if request is not None:
        if not str(request).strip():
            raise ValueError("b-route-stage5-obligations --request must be nonempty when provided")
        cmd += ["--request", str(request)]
    return cmd


def build_b_route_chapter5_readiness_cmd(m, args) -> list[str]:
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("reconcile_b_route_chapter5_readiness.py")),
    ]
    for attr, flag in (
        ("root", "--root"),
        ("stage", "--stage"),
        ("task_id", "--task-id"),
    ):
        value = getattr(args, attr, None)
        if value is None or not str(value).strip():
            raise ValueError(f"b-route-chapter5-readiness requires nonempty {flag}")
        cmd += [flag, str(value)]
    for attr, flag in (
        ("decisions", "--decisions"),
        ("operation", "--operation"),
        ("out", "--out"),
        ("readiness_out", "--readiness-out"),
        ("reconciliation", "--reconciliation"),
        ("readiness", "--readiness"),
        ("lock_mode", "--lock-mode"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            if not str(value).strip():
                raise ValueError(f"b-route-chapter5-readiness optional {flag} must be nonempty when provided")
            cmd += [flag, str(value)]
    for audit_ref in getattr(args, "audit_ref", None) or []:
        if not str(audit_ref).strip():
            raise ValueError("b-route-chapter5-readiness --audit-ref entries must be nonempty")
        cmd += ["--audit-ref", str(audit_ref)]
    for attr, flag in (
        ("no_latest", "--no-latest"),
        ("dry_run", "--dry-run"),
        ("record_technical_debt", "--record-technical-debt"),
        ("require_full_audit_proof", "--require-full-audit-proof"),
    ):
        if getattr(args, attr, False):
            cmd.append(flag)
    return cmd


def build_b_route_chapter6_gate_cmd(m, args) -> list[str]:
    if getattr(args, "write", False) or getattr(args, "apply", False):
        raise ValueError("b-route-chapter6-gate is strictly read-only and rejects write/apply flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("check_b_route_chapter6_gate.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or not str(root).strip():
        raise ValueError("b-route-chapter6-gate requires nonempty --root")
    cmd += ["--root", str(root)]
    task_id = getattr(args, "task_id", None)
    if task_id is None or not str(task_id).strip():
        raise ValueError("b-route-chapter6-gate requires nonempty --task-id")
    cmd += ["--task-id", str(task_id)]
    for attr, flag in (
        ("operation", "--operation"),
        ("lock_mode", "--lock-mode"),
        ("expected_input_set_digest", "--expected-input-set-digest"),
        ("report", "--report"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            if not str(value).strip():
                raise ValueError(f"b-route-chapter6-gate optional {flag} must be nonempty when provided")
            cmd += [flag, str(value)]
    return cmd


def build_b_route_defect_routing_cmd(m, args) -> list[str]:
    if getattr(args, "write", False) or getattr(args, "apply", False):
        raise ValueError("b-route-defect-routing is strictly read-only and rejects write/apply flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("check_b_route_defect_routing.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or not str(root).strip():
        raise ValueError("b-route-defect-routing requires nonempty --root")
    cmd += ["--root", str(root)]
    task_id = getattr(args, "task_id", None)
    if task_id is None or not str(task_id).strip():
        raise ValueError("b-route-defect-routing requires nonempty --task-id")
    cmd += ["--task-id", str(task_id)]
    for attr, flag in (
        ("run_dir", "--run-dir"),
        ("defect_input", "--defect-input"),
        ("delta_intents", "--delta-intents"),
        ("fix_through", "--fix-through"),
        ("report", "--report"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            if not str(value).strip():
                raise ValueError(f"b-route-defect-routing optional {flag} must be nonempty when provided")
            cmd += [flag, str(value)]
    return cmd


def build_b_route_chapter7_slice_cmd(m, args) -> list[str]:
    if getattr(args, "write", False) or getattr(args, "apply", False):
        raise ValueError("b-route-chapter7-slice is strictly read-only and rejects write/apply flags")
    cmd = [
        m.sys.executable,
        "-B",
        str(m.Path(m.__file__).resolve().with_name("check_b_route_chapter7_slice.py")),
    ]
    root = getattr(args, "root", ".")
    if root is None or not str(root).strip():
        raise ValueError("b-route-chapter7-slice requires nonempty --root")
    cmd += ["--root", str(root)]
    flow_id = getattr(args, "flow_id", None)
    slice_name = getattr(args, "slice", None)
    task_ids = list(getattr(args, "task_id", None) or [])
    if not flow_id and not slice_name and not task_ids:
        raise ValueError("b-route-chapter7-slice requires at least one of --flow-id, --slice, or --task-id")
    for tid in task_ids:
        if not str(tid).strip():
            raise ValueError("b-route-chapter7-slice --task-id entries must be nonempty")
        cmd += ["--task-id", str(tid)]
    for attr, flag in (
        ("flow_id", "--flow-id"),
        ("slice", "--slice"),
        ("profile", "--profile"),
        ("evidence_dir", "--evidence-dir"),
        ("ui_evidence", "--ui-evidence"),
        ("gap_input", "--gap-input"),
        ("operation", "--operation"),
        ("report", "--report"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            if not str(value).strip():
                raise ValueError(f"b-route-chapter7-slice optional {flag} must be nonempty when provided")
            cmd += [flag, str(value)]
    return cmd
