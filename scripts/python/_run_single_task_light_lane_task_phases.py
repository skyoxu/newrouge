"""Run the configured sequential or phased light lane."""

from __future__ import annotations


def _record_task_steps(m, row, step_map, step_names, steps):
    ordered = [step_map[name] for name in step_names if name in step_map]
    failed_steps = m._collect_failed_steps(step_map, ordered_step_names=step_names)
    row["steps"] = ordered
    row["failed_steps"] = failed_steps
    row["first_failed_step"] = failed_steps[0] if failed_steps else ""
    row["ok"] = (len(failed_steps) == 0 and len(ordered) == len(steps))




def _run_first_phase(m, run, progress, phase1_items):
    for idx, task_id in enumerate(run.selected, start=1):
        existing_row = progress.updated.get(task_id)
        if m._row_is_complete(existing_row, step_names=run.step_names):
            progress.skip_completed(task_id)
            continue
        print(f"[phase1 {idx}/{len(run.selected)}] run task {task_id}")
        row = dict(existing_row) if isinstance(existing_row, dict) else {"task_id": task_id, "steps": []}
        step_map, phase_start_index, reused_successful_steps, resumed_from_step = m._prepare_phase_resume(
            existing_row,
            target_step_names=run.phase1_step_names,
        )
        if resumed_from_step:
            row["phase1_resumed_from_step"] = resumed_from_step
        if reused_successful_steps:
            row["phase1_reused_successful_steps"] = list(reused_successful_steps)
        run.run_steps(task_id, step_map, phase1_items[phase_start_index:])
        _record_task_steps(m, row, step_map, run.step_names, run.steps)
        progress.updated[task_id] = row
        progress.flush(last_task_id=task_id)


def _run_second_phase(m, run, progress, phase2_items, phase2_candidates):
    for idx, task_id in enumerate(phase2_candidates, start=1):
        existing_row = progress.updated.get(task_id)
        print(f"[phase2 {idx}/{len(phase2_candidates)}] run task {task_id}")
        row = dict(existing_row) if isinstance(existing_row, dict) else {"task_id": task_id, "steps": []}
        step_map, phase_start_index, reused_successful_steps, resumed_from_step = m._prepare_phase_resume(
            existing_row,
            target_step_names=run.phase2_step_names,
        )
        if resumed_from_step:
            row["phase2_resumed_from_step"] = resumed_from_step
        if reused_successful_steps:
            row["phase2_reused_successful_steps"] = list(reused_successful_steps)
        run.run_steps(task_id, step_map, phase2_items[phase_start_index:])
        _record_task_steps(m, row, step_map, run.step_names, run.steps)
        progress.updated[task_id] = row
        progress.flush(last_task_id=task_id)


def run_extract_first(m, run, progress):
    progress.summary["phase"] = "phase1"
    phase1_items = [(name, run.step_lookup[name]) for name in run.phase1_step_names]
    _run_first_phase(m, run, progress, phase1_items)

    phase2_candidates: list[int] = []
    for task_id in run.selected:
        row = progress.updated.get(task_id)
        if m._row_is_complete(row, step_names=run.step_names):
            continue
        extract_step = m._existing_step_map(row).get("extract")
        if isinstance(extract_step, dict) and not bool(extract_step.get("skipped")) and int(extract_step.get("rc") or 0) == 0:
            phase2_candidates.append(task_id)
    progress.summary["phase"] = "phase2"
    progress.summary["phase2_candidate_task_ids"] = [int(task_id) for task_id in phase2_candidates]
    phase2_items = [(name, run.step_lookup[name]) for name in run.phase2_step_names]
    _run_second_phase(m, run, progress, phase2_items, phase2_candidates)
    progress.summary.pop("phase", None)


def run_sequential(m, run, progress):
    for idx, task_id in enumerate(run.selected, start=1):
        existing_row = progress.updated.get(task_id)
        if m._row_is_complete(existing_row, step_names=run.step_names):
            progress.skip_completed(task_id)
            continue

        print(f"[{idx}/{len(run.selected)}] run task {task_id}")
        row = {"task_id": task_id, "steps": []}
        step_map, resume_start_index, resumed_from_step, reused_successful_steps = m._prepare_failed_row_resume(
            existing_row,
            step_names=run.step_names,
            resume_failed_task_from=str(run.args.resume_failed_task_from),
        )
        if resumed_from_step:
            row["resumed_from_step"] = resumed_from_step
            row["reused_successful_steps"] = list(reused_successful_steps)
        else:
            resume_start_index = 0

        run.run_steps(task_id, step_map, run.steps[resume_start_index:])
        _record_task_steps(m, row, step_map, run.step_names, run.steps)
        progress.updated[task_id] = row
        progress.flush(last_task_id=task_id)
