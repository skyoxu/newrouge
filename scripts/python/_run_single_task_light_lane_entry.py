"""Prepare the light lane and publish final results."""

from __future__ import annotations

if __package__:
    from . import _run_single_task_light_lane_task_phases as _task_phases
else:
    import _run_single_task_light_lane_task_phases as _task_phases
from typing import Any


def _valid_task_id_text(args, ch6_gate):
    if str(args.task_ids or "").strip():
        for raw_token in str(args.task_ids).split(","):
            token = raw_token.strip()
            if not token or ch6_gate.STRICT_TASK_ID_RE.fullmatch(token) is None:
                print(f"[run_single_task_light_lane] ERROR: --task-ids must contain ASCII positive integers: {raw_token!r}")
                return False
    return True


def _legacy_lane_blocked(ch6_gate, root, selected):
    import _b_route_task_resolver as task_resolver

    for tid_check in selected:
        presence = ch6_gate.detect_b_route_presence(root, tid_check)
        if (
            presence.get("has_b_traces")
            or presence.get("capability_apply_pending")
            or presence.get("pending_journals")
            or presence.get("na_labels")
        ):
            origin = task_resolver.resolve_task_origin(root, tid_check)
            route = str(origin.get("route") or "blocked")
            if route in ("B", "blocked") or not origin.get("ok") or not origin.get("stable"):
                gate_res = ch6_gate.evaluate_chapter6_gate(root, tid_check, consumer="run_single_task_light_lane")
                reason_code = (
                    "conflict"
                    if route == "B" and gate_res.get("ok")
                    else str(gate_res.get("reason_code") or "conflict")
                )
                return_stage = (
                    "5"
                    if route == "B" and gate_res.get("ok")
                    else str(gate_res.get("return_stage") or "5")
                )
                print(
                    f"[run_single_task_light_lane] BLOCKED legacy 5.1 light lane on B-route/blocked task={tid_check}: "
                    f"route={route} reason_code={reason_code} return_stage={return_stage}"
                )
                return True
            if route == "A":
                gate_res = ch6_gate.evaluate_chapter6_gate(root, tid_check, consumer="run_single_task_light_lane")
                if not gate_res.get("ok"):
                    print(ch6_gate.format_gate_block_message("run_single_task_light_lane", gate_res))
                    return True
    return False


class _LaneRun:
    def __init__(self, m, args, root, selected):
        self.m = m
        out_dir = m.Path(args.out_dir) if str(args.out_dir).strip() else m._default_out_dir(root)
        out_dir.mkdir(parents=True, exist_ok=True)
        summary_path = out_dir / "summary.json"
        align_apply = not bool(args.no_align_apply)
        fill_refs_mode_resolved = m._resolve_fill_refs_mode(str(args.fill_refs_mode), selected_count=len(selected))
        batch_lane_resolved = m._resolve_batch_lane(str(args.batch_lane), selected_count=len(selected))
        steps = m._apply_fill_refs_mode(
            m._steps(
                align_apply=align_apply,
                delivery_profile=str(args.delivery_profile),
                llm_timeout_sec=args.llm_timeout_sec,
                max_rewrite_change_ratio=float(args.max_rewrite_change_ratio or 0.0),
            ),
            fill_refs_mode=fill_refs_mode_resolved,
        )
        downstream_on_extract_fail_resolved = m._resolve_downstream_on_extract_fail(
            str(args.downstream_on_extract_fail),
            selected_count=len(selected),
        )
        downstream_on_extract_family_fail_resolved = str(args.downstream_on_extract_family_fail)
        if batch_lane_resolved == "extract-first" and downstream_on_extract_fail_resolved == "continue":
            downstream_on_extract_fail_resolved = "skip-soft"
        step_lookup = {name: cmd for name, cmd in steps}
        phase1_step_names = [name for name in ["preflight_extract_guard", "extract", "align"] if name in step_lookup]
        phase2_step_names = [name for name, _cmd in steps if name not in phase1_step_names]
        step_names = [name for name, _ in steps]
        resume_scope = m._build_resume_scope(
            selected=selected,
            delivery_profile=str(args.delivery_profile),
            align_apply=align_apply,
            fill_refs_after_extract_fail=str(args.fill_refs_after_extract_fail),
            downstream_on_extract_fail=downstream_on_extract_fail_resolved,
            downstream_on_extract_family_fail=downstream_on_extract_family_fail_resolved,
            fill_refs_mode=fill_refs_mode_resolved,
            batch_lane=batch_lane_resolved,
            max_rewrite_change_ratio=float(args.max_rewrite_change_ratio or 0.0),
        )
        self.args = args
        self.root = root
        self.selected = selected
        self.out_dir = out_dir
        self.summary_path = summary_path
        self.align_apply = align_apply
        self.fill_refs_mode_resolved = fill_refs_mode_resolved
        self.batch_lane_resolved = batch_lane_resolved
        self.steps = steps
        self.downstream_on_extract_fail_resolved = downstream_on_extract_fail_resolved
        self.downstream_on_extract_family_fail_resolved = downstream_on_extract_family_fail_resolved
        self.step_lookup = step_lookup
        self.phase1_step_names = phase1_step_names
        self.phase2_step_names = phase2_step_names
        self.step_names = step_names
        self.resume_scope = resume_scope

    def run_steps(self, task_id, step_map, step_items):
        self.m._run_named_steps_for_task(
            root=self.root,
            out_dir=self.out_dir,
            task_id=task_id,
            step_map=step_map,
            step_items=step_items,
            delivery_profile=str(self.args.delivery_profile),
            explicit_timeout_sec=self.args.timeout_sec,
            llm_timeout_sec=self.args.llm_timeout_sec,
            fill_refs_after_extract_fail=str(self.args.fill_refs_after_extract_fail),
            downstream_on_extract_fail=self.downstream_on_extract_fail_resolved,
            downstream_on_extract_family_fail=self.downstream_on_extract_family_fail_resolved,
            stop_on_step_failure=bool(self.args.stop_on_step_failure),
        )

    def refresh_route(self, summary, *, planning_mode=False):
        self.m._refresh_route_contract(
            summary,
            root=self.root,
            selected=self.selected,
            delivery_profile=str(self.args.delivery_profile),
            align_apply=self.align_apply,
            fill_refs_after_extract_fail=str(self.args.fill_refs_after_extract_fail),
            fill_refs_mode=self.fill_refs_mode_resolved,
            downstream_on_extract_fail=self.downstream_on_extract_fail_resolved,
            downstream_on_extract_family_fail=self.downstream_on_extract_family_fail_resolved,
            batch_lane=self.batch_lane_resolved,
            wrapper_timeout_sec=self.args.timeout_sec,
            llm_timeout_sec=self.args.llm_timeout_sec,
            **({"planning_mode": True} if planning_mode else {}),
        )


def _write_self_check(m, run):
    payload = {
        "status": "ok",
        "task_count": len(run.selected),
        "task_id_start": run.selected[0],
        "task_id_end": run.selected[-1],
        "steps": run.step_names,
        "delivery_profile": str(run.args.delivery_profile),
        "out_dir": str(run.out_dir).replace("\\", "/"),
        "resume_scope": run.resume_scope,
        "resume_failed_task_from": str(run.args.resume_failed_task_from),
        "fill_refs_after_extract_fail": str(run.args.fill_refs_after_extract_fail),
        "fill_refs_mode_requested": str(run.args.fill_refs_mode),
        "fill_refs_mode_resolved": run.fill_refs_mode_resolved,
        "max_rewrite_change_ratio": float(run.args.max_rewrite_change_ratio or 0.0),
        "downstream_on_extract_fail_requested": str(run.args.downstream_on_extract_fail),
        "downstream_on_extract_fail_resolved": run.downstream_on_extract_fail_resolved,
        "downstream_on_extract_family_fail_requested": str(run.args.downstream_on_extract_family_fail),
        "downstream_on_extract_family_fail_resolved": run.downstream_on_extract_family_fail_resolved,
        "batch_lane_requested": str(run.args.batch_lane),
        "batch_lane_resolved": run.batch_lane_resolved,
        "phase1_step_names": run.phase1_step_names,
        "phase2_step_names": run.phase2_step_names,
    }
    run.refresh_route(payload, planning_mode=True)
    next_action = m._derive_summary_next_action(payload)
    payload["recommended_next_action"] = str(next_action.get("action") or "")
    payload["recommended_next_action_why"] = str(next_action.get("why") or "")
    m._write_json(run.summary_path, payload)
    print(
        f"SINGLE_TASK_LIGHT_LANE_SELF_CHECK status=ok tasks={len(run.selected)} "
        f"range=T{run.selected[0]}-T{run.selected[-1]} out={str(run.summary_path).replace('\\', '/')}"
    )
    return 0


def _load_run_summary(m, run):
    old_summary = None if bool(run.args.no_resume) else m._load_summary(run.summary_path)
    summary: dict[str, Any]
    if isinstance(old_summary, dict) and m._summary_scope_matches(old_summary, run.resume_scope):
        summary = old_summary
    else:
        summary = {}
    if not isinstance(summary.get("results"), list):
        summary["results"] = []
    summary.setdefault("cmd", "run_single_task_light_lane")
    summary.setdefault("started_at", m.dt.datetime.now().isoformat(timespec="seconds"))
    summary["task_id_start"] = run.selected[0]
    summary["task_id_end"] = run.selected[-1]
    summary["task_count"] = len(run.selected)
    summary["delivery_profile"] = str(run.args.delivery_profile)
    summary["align_apply"] = run.align_apply
    summary["out_dir"] = str(run.out_dir).replace("\\", "/")
    summary["status"] = "running"
    summary["resume_scope"] = run.resume_scope
    summary["resume_failed_task_from"] = str(run.args.resume_failed_task_from)
    summary["fill_refs_after_extract_fail"] = str(run.args.fill_refs_after_extract_fail)
    summary["fill_refs_mode_requested"] = str(run.args.fill_refs_mode)
    summary["fill_refs_mode_resolved"] = run.fill_refs_mode_resolved
    summary["max_rewrite_change_ratio"] = float(run.args.max_rewrite_change_ratio or 0.0)
    summary["downstream_on_extract_fail_requested"] = str(run.args.downstream_on_extract_fail)
    summary["downstream_on_extract_fail_resolved"] = run.downstream_on_extract_fail_resolved
    summary["downstream_on_extract_family_fail_requested"] = str(run.args.downstream_on_extract_family_fail)
    summary["downstream_on_extract_family_fail_resolved"] = run.downstream_on_extract_family_fail_resolved
    summary["batch_lane_requested"] = str(run.args.batch_lane)
    summary["batch_lane_resolved"] = run.batch_lane_resolved
    summary["phase1_step_names"] = run.phase1_step_names
    summary["phase2_step_names"] = run.phase2_step_names
    summary["llm_timeout_sec"] = int(run.args.llm_timeout_sec) if run.args.llm_timeout_sec is not None else None
    summary["wrapper_timeout_sec"] = int(run.args.timeout_sec) if run.args.timeout_sec is not None else None
    summary["resume_reused"] = bool(isinstance(old_summary, dict) and m._summary_scope_matches(old_summary, run.resume_scope))
    summary["resume_scope_reset"] = bool(isinstance(old_summary, dict) and not m._summary_scope_matches(old_summary, run.resume_scope))

    existing = m._index_results(summary["results"])
    updated: dict[int, dict[str, Any]] = {task_id: row for task_id, row in existing.items() if task_id in set(run.selected)}
    return summary, updated



class _LaneProgress:
    def __init__(self, m, run, summary, updated):
        self.m = m
        self.run = run
        self.summary = summary
        self.updated = updated
        self.skipped_completed = 0

    def skip_completed(self, task_id):
        self.skipped_completed += 1
        self.flush(last_task_id=task_id)

    def flush(self, *, last_task_id):
        self.summary["results"] = [self.updated[key] for key in sorted(self.updated.keys())]
        self.m._rebuild_counts(self.summary)
        self.summary["remaining_tasks"] = max(0, len(self.run.selected) - int(self.summary.get("processed_tasks", 0)))
        self.summary["last_task_id"] = last_task_id
        self.summary["last_updated_at"] = self.m.dt.datetime.now().isoformat(timespec="seconds")
        self.summary["skipped_completed_tasks"] = self.skipped_completed
        self.run.refresh_route(self.summary)
        self.m._write_json(self.run.summary_path, self.summary)


def _finish_lane_run(m, run, progress):
    m._rebuild_counts(progress.summary)
    progress.summary["remaining_tasks"] = max(0, len(run.selected) - int(progress.summary.get("processed_tasks", 0)))
    progress.summary["status"] = "ok" if int(progress.summary.get("failed_tasks", 0)) == 0 else "fail"
    progress.summary["finished_at"] = m.dt.datetime.now().isoformat(timespec="seconds")
    progress.summary["skipped_completed_tasks"] = progress.skipped_completed
    run.refresh_route(progress.summary)
    m._write_json(run.summary_path, progress.summary)
    print(
        "SINGLE_TASK_LIGHT_LANE "
        f"status={progress.summary['status']} processed={progress.summary.get('processed_tasks', 0)}/{len(run.selected)} "
        f"passed={progress.summary.get('passed_tasks', 0)} failed={progress.summary.get('failed_tasks', 0)} "
        f"out={str(run.summary_path).replace('\\', '/')}"
    )
    return 0 if progress.summary["status"] == "ok" else 1


def build_parser(m) -> argparse.ArgumentParser:
    parser = m.argparse.ArgumentParser(description="Run workflow 5.1 single-task light lane with full-step execution.")
    parser.add_argument("--task-ids", default="", help="Optional CSV task ids override (e.g. 12,14,21).")
    parser.add_argument("--task-id-start", type=int, default=1)
    parser.add_argument("--task-id-end", type=int, default=0, help="0 means until max task id.")
    parser.add_argument("--max-tasks", type=int, default=0, help="0 means all selected tasks.")
    parser.add_argument("--timeout-sec", type=int, default=None, help="Wrapper timeout per step in seconds (default: auto > inner step timeout).")
    parser.add_argument("--llm-timeout-sec", type=int, default=None, help="Forwarded inner timeout for LLM-backed 5.1 steps.")
    parser.add_argument("--out-dir", default="", help="Output directory. Default: logs/ci/<date>/single-task-light-lane-v2")
    parser.add_argument("--no-resume", action="store_true", help="Ignore existing summary.json and rerun from scratch.")
    parser.add_argument(
        "--fill-refs-after-extract-fail",
        default="skip",
        choices=["skip", "continue"],
        help="Whether fill-refs steps should still run after extract fails.",
    )
    parser.add_argument(
        "--fill-refs-mode",
        default="auto",
        choices=["auto", "none", "dry", "write-verify"],
        help="Whether batch runs should skip fill-refs entirely, keep dry only, or run write+verify. 'auto' => none for multi-task and write-verify for single-task.",
    )
    parser.add_argument(
        "--downstream-on-extract-fail",
        default="auto",
        choices=["auto", "continue", "skip-soft", "skip-all"],
        help="How later steps should behave after extract fails. 'auto' resolves to continue for one task and skip-soft for multi-task batches.",
    )
    parser.add_argument(
        "--downstream-on-extract-family-fail",
        default="auto",
        choices=["auto", "off", "continue", "skip-soft", "skip-all"],
        help="Family-aware override after extract fails. 'auto' skip-all for timeout / obligations-fail and skip-soft for model-output-invalid families.",
    )
    parser.add_argument(
        "--batch-lane",
        default="auto",
        choices=["auto", "standard", "extract-first"],
        help="Batch execution style. 'auto' resolves to extract-first for multi-task batches and standard for one task.",
    )
    parser.add_argument(
        "--resume-failed-task-from",
        default="always-rerun",
        choices=["always-rerun", "first-failed-step"],
        help="When resuming a failed task, rerun all steps or reuse the successful prefix and restart from the first failed step.",
    )
    parser.add_argument("--stop-on-step-failure", action="store_true", help="Stop remaining steps in one task when one step fails.")
    parser.add_argument("--no-align-apply", action="store_true", help="Do not pass --apply to align step (read-only mode).")
    parser.add_argument(
        "--max-rewrite-change-ratio",
        type=float,
        default=0.0,
        help="Forwarded to align step; hard-fail rewrite-only acceptance lines that change more than this ratio (0 disables).",
    )
    parser.add_argument(
        "--delivery-profile",
        default=str(m.os.environ.get("DELIVERY_PROFILE") or "fast-ship"),
        choices=["playable-ea", "fast-ship", "standard"],
        help="Delivery profile for light-lane LLM steps.",
    )
    parser.add_argument("--self-check", action="store_true", help="Print resolved task range and step names, then exit.")
    return parser


def main(m) -> int:
    args = m.build_parser().parse_args()
    root = m._repo_root()
    import _b_route_chapter6_gate as ch6_gate

    if not _valid_task_id_text(args, ch6_gate):
        return 2
    selected = m._select_task_ids(root, args)
    if not selected:
        print("SINGLE_TASK_LIGHT_LANE status=fail reason=no_selected_tasks")
        return 2

    if not bool(args.self_check) and _legacy_lane_blocked(ch6_gate, root, selected):
        return 2

    run = _LaneRun(m, args, root, selected)
    if bool(args.self_check):
        return _write_self_check(m, run)
    summary, updated = _load_run_summary(m, run)
    progress = _LaneProgress(m, run, summary, updated)
    if run.batch_lane_resolved == "extract-first" and len(selected) > 1:
        _task_phases.run_extract_first(m, run, progress)
    else:
        _task_phases.run_sequential(m, run, progress)
    return _finish_lane_run(m, run, progress)
