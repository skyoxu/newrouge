"""Build execution, chapter, and project health commands."""

from __future__ import annotations


def build_apply_chapter7_status_patch_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/apply_chapter7_status_patch.py",
        "--patch",
        args.patch,
    ]
    if getattr(args, "repo_root", ""):
        cmd += ["--repo-root", args.repo_root]
    if args.dry_run:
        cmd.append("--dry-run")
    if args.out_json:
        cmd += ["--out-json", args.out_json]
    if args.self_check:
        cmd.append("--self-check")
    return cmd


def build_new_execution_plan_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/new_execution_plan.py",
        "--title",
        args.title,
    ]
    if args.status:
        cmd += ["--status", args.status]
    if args.goal:
        cmd += ["--goal", args.goal]
    if args.scope:
        cmd += ["--scope", args.scope]
    if args.current_step:
        cmd += ["--current-step", args.current_step]
    if args.stop_loss:
        cmd += ["--stop-loss", args.stop_loss]
    if args.next_action:
        cmd += ["--next-action", args.next_action]
    if args.exit_criteria:
        cmd += ["--exit-criteria", args.exit_criteria]
    for item in args.adr:
        cmd += ["--adr", item]
    for item in args.decision_log:
        cmd += ["--decision-log", item]
    if args.task_id:
        cmd += ["--task-id", args.task_id]
    if args.run_id:
        cmd += ["--run-id", args.run_id]
    if args.latest_json:
        cmd += ["--latest-json", args.latest_json]
    if args.output:
        cmd += ["--output", args.output]
    return cmd


def build_new_decision_log_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/new_decision_log.py",
        "--title",
        args.title,
    ]
    if args.status:
        cmd += ["--status", args.status]
    if args.why_now:
        cmd += ["--why-now", args.why_now]
    if args.context:
        cmd += ["--context", args.context]
    if args.decision:
        cmd += ["--decision", args.decision]
    if args.consequences:
        cmd += ["--consequences", args.consequences]
    if args.recovery_impact:
        cmd += ["--recovery-impact", args.recovery_impact]
    if args.validation:
        cmd += ["--validation", args.validation]
    if args.supersedes:
        cmd += ["--supersedes", args.supersedes]
    if args.superseded_by:
        cmd += ["--superseded-by", args.superseded_by]
    for item in args.adr:
        cmd += ["--adr", item]
    for item in args.execution_plan:
        cmd += ["--execution-plan", item]
    if args.task_id:
        cmd += ["--task-id", args.task_id]
    if args.run_id:
        cmd += ["--run-id", args.run_id]
    if args.latest_json:
        cmd += ["--latest-json", args.latest_json]
    if args.output:
        cmd += ["--output", args.output]
    return cmd


def build_resume_task_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/resume_task.py",
    ]
    if args.repo_root:
        cmd += ["--repo-root", args.repo_root]
    if args.task_id:
        cmd += ["--task-id", args.task_id]
    if args.run_id:
        cmd += ["--run-id", args.run_id]
    if args.latest:
        cmd += ["--latest", args.latest]
    if args.out_json:
        cmd += ["--out-json", args.out_json]
    if args.out_md:
        cmd += ["--out-md", args.out_md]
    if getattr(args, "recommendation_only", False):
        cmd += ["--recommendation-only"]
    recommendation_format = str(getattr(args, "recommendation_format", "") or "").strip()
    if recommendation_format:
        cmd += ["--recommendation-format", recommendation_format]
    return cmd


def build_inspect_run_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/inspect_run.py",
    ]
    if args.repo_root:
        cmd += ["--repo-root", args.repo_root]
    if args.latest:
        cmd += ["--latest", args.latest]
    if args.kind:
        cmd += ["--kind", args.kind]
    if args.task_id:
        cmd += ["--task-id", args.task_id]
    if args.run_id:
        cmd += ["--run-id", args.run_id]
    if args.out_json:
        cmd += ["--out-json", args.out_json]
    if getattr(args, "recommendation_only", False):
        cmd += ["--recommendation-only"]
    recommendation_format = str(getattr(args, "recommendation_format", "") or "").strip()
    if recommendation_format:
        cmd += ["--recommendation-format", recommendation_format]
    return cmd


def build_chapter6_route_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/chapter6_route.py",
    ]
    if args.repo_root:
        cmd += ["--repo-root", args.repo_root]
    if args.task_id:
        cmd += ["--task-id", args.task_id]
    if args.run_id:
        cmd += ["--run-id", args.run_id]
    if args.latest:
        cmd += ["--latest", args.latest]
    if getattr(args, "record_residual", False):
        cmd += ["--record-residual"]
    if args.out_json:
        cmd += ["--out-json", args.out_json]
    if args.out_md:
        cmd += ["--out-md", args.out_md]
    if getattr(args, "recommendation_only", False):
        cmd += ["--recommendation-only"]
    recommendation_format = str(getattr(args, "recommendation_format", "") or "").strip()
    if recommendation_format:
        cmd += ["--recommendation-format", recommendation_format]
    return cmd


def build_run_single_task_chapter6_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/run_single_task_chapter6_lane.py",
        "--task-id",
        args.task_id,
    ]
    if args.godot_bin:
        cmd += ["--godot-bin", args.godot_bin]
    if args.delivery_profile:
        cmd += ["--delivery-profile", args.delivery_profile]
    if args.security_profile:
        cmd += ["--security-profile", args.security_profile]
    if args.fix_through:
        cmd += ["--fix-through", args.fix_through]
    if args.out_dir:
        cmd += ["--out-dir", args.out_dir]
    for name in ("frozen_context", "impact_report", "revision", "binding_evidence", "milestone_handoff", "milestone_regression_summary"):
        value = str(getattr(args, name, "") or "").strip()
        if value:
            cmd += [f"--{name.replace('_', '-')}", value]
    for signal in getattr(args, "execution_plan_signal", None) or []:
        sig_text = str(signal or "").strip()
        if sig_text:
            cmd += ["--execution-plan-signal", sig_text]
    if getattr(args, "self_check", False):
        cmd.append("--self-check")
    return cmd


def build_run_chapter7_ui_wiring_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/run_chapter7_ui_wiring.py",
    ]
    if getattr(args, 'repo_root', ''):
        cmd += ["--repo-root", args.repo_root]
    if getattr(args, 'delivery_profile', ''):
        cmd += ["--delivery-profile", args.delivery_profile]
    if getattr(args, 'tasks_json_path', ''):
        cmd += ["--tasks-json-path", args.tasks_json_path]
    if getattr(args, 'tasks_back_path', ''):
        cmd += ["--tasks-back-path", args.tasks_back_path]
    if getattr(args, 'tasks_gameplay_path', ''):
        cmd += ["--tasks-gameplay-path", args.tasks_gameplay_path]
    if getattr(args, 'overlay_root_path', ''):
        cmd += ["--overlay-root-path", args.overlay_root_path]
    if getattr(args, 'ui_gdd_flow_path', ''):
        cmd += ["--ui-gdd-flow-path", args.ui_gdd_flow_path]
    if getattr(args, 'alignment_audit_path', ''):
        cmd += ["--alignment-audit-path", args.alignment_audit_path]
    if getattr(args, 'wiring_audit_path', ''):
        cmd += ["--wiring-audit-path", args.wiring_audit_path]
    if getattr(args, 'chapter7_profile_path', ''):
        cmd += ["--chapter7-profile-path", args.chapter7_profile_path]
    if getattr(args, 'repo_label', ''):
        cmd += ["--repo-label", args.repo_label]
    if getattr(args, 'back_story_id', ''):
        cmd += ["--back-story-id", args.back_story_id]
    if getattr(args, 'gameplay_story_id', ''):
        cmd += ["--gameplay-story-id", args.gameplay_story_id]
    if getattr(args, 'write_doc', False):
        cmd.append("--write-doc")
    if getattr(args, 'create_tasks', False):
        cmd.append("--create-tasks")
    for item in getattr(args, 'slice', None) or []:
        if str(item).strip():
            cmd += ["--slice", str(item)]
    if getattr(args, 'flow_id', ''):
        cmd += ["--flow-id", args.flow_id]
    if getattr(args, 'out_json', ''):
        cmd += ["--out-json", args.out_json]
    if getattr(args, 'self_check', False):
        cmd.append("--self-check")
    return cmd


def build_run_chapter7_backlog_gap_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/run_chapter7_backlog_gap.py",
    ]
    if getattr(args, 'repo_root', ''):
        cmd += ["--repo-root", args.repo_root]
    if getattr(args, 'delivery_profile', ''):
        cmd += ["--delivery-profile", args.delivery_profile]
    if getattr(args, 'tasks_json_path', ''):
        cmd += ["--tasks-json-path", args.tasks_json_path]
    if getattr(args, 'tasks_back_path', ''):
        cmd += ["--tasks-back-path", args.tasks_back_path]
    if getattr(args, 'tasks_gameplay_path', ''):
        cmd += ["--tasks-gameplay-path", args.tasks_gameplay_path]
    if getattr(args, 'design_doc_path', ''):
        cmd += ["--design-doc-path", args.design_doc_path]
    if getattr(args, 'epics_doc_path', ''):
        cmd += ["--epics-doc-path", args.epics_doc_path]
    if getattr(args, 'duplicate_audit_path', ''):
        cmd += ["--duplicate-audit-path", args.duplicate_audit_path]
    for item in getattr(args, 'slice', None) or []:
        if str(item).strip():
            cmd += ["--slice", str(item)]
    if getattr(args, 'flow_id', ''):
        cmd += ["--flow-id", args.flow_id]
    if getattr(args, 'chapter7_profile_path', ''):
        cmd += ["--chapter7-profile-path", args.chapter7_profile_path]
    if getattr(args, 'ui_evidence', ''):
        cmd += ["--ui-evidence", args.ui_evidence]
    if getattr(args, 'out_json', ''):
        cmd += ["--out-json", args.out_json]
    if getattr(args, 'self_check', False):
        cmd.append("--self-check")
    return cmd


def build_detect_project_stage_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/detect_project_stage.py",
    ]
    if args.repo_root:
        cmd += ["--repo-root", args.repo_root]
    return cmd


def build_doctor_project_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/doctor_project.py",
    ]
    if args.repo_root:
        cmd += ["--repo-root", args.repo_root]
    return cmd


def build_check_directory_boundaries_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/check_directory_boundaries.py",
    ]
    if args.repo_root:
        cmd += ["--repo-root", args.repo_root]
    return cmd


def build_project_health_scan_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/project_health_scan.py",
    ]
    if args.repo_root:
        cmd += ["--repo-root", args.repo_root]
    if getattr(args, "serve", False):
        cmd.append("--serve")
    port = int(getattr(args, "port", 0) or 0)
    if port > 0:
        cmd += ["--port", str(port)]
    return cmd


def build_serve_project_health_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/serve_project_health.py",
    ]
    if args.repo_root:
        cmd += ["--repo-root", args.repo_root]
    port = int(getattr(args, "port", 0) or 0)
    if port > 0:
        cmd += ["--port", str(port)]
    return cmd
