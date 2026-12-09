"""Read and validate committed acceptance fixture, task and metric inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _is_example_task_fixture_payload(m, tasks_json: Path, tasks_back: Path, tasks_gameplay: Path) -> bool:
    try:
        if not (tasks_json.exists() and tasks_back.exists() and tasks_gameplay.exists()):
            return False
        master = m.codec.strict_json_loads(tasks_json.read_text(encoding="utf-8"))
        back = m.codec.strict_json_loads(tasks_back.read_text(encoding="utf-8"))
        gameplay = m.codec.strict_json_loads(tasks_gameplay.read_text(encoding="utf-8"))
    except Exception:
        return False
    if not isinstance(back, list) or not isinstance(gameplay, list):
        return False
    if len(back) <= 2 and len(gameplay) <= 2:
        back_ids = {str(x.get("id")) for x in back if isinstance(x, dict)}
        gameplay_ids = {str(x.get("id")) for x in gameplay if isinstance(x, dict)}
        if {"EX-0011", "T1-back"} & back_ids or {"EX-0011", "T1-gameplay"} & gameplay_ids:
            return True
    tasks = ((master.get("master") or {}).get("tasks") or []) if isinstance(master, dict) else []
    if isinstance(tasks, list):
        for item in tasks:
            if isinstance(item, dict) and str(item.get("title") or "").strip() == "Template Task1 evidence gate demo":
                return True
    return False


def _restore_task_triplet_from_head_if_needed(m) -> None:
    root = m.repo_root()
    import sys

    python_scripts_dir = str(Path(m.__file__).resolve().parents[1] / "python")
    if python_scripts_dir not in sys.path:
        sys.path.insert(0, python_scripts_dir)
    import _b_route_chapter6_gate as _ch6_gate

    presence = _ch6_gate.detect_b_route_presence(root)
    if presence.get("has_b_traces") or presence.get("capability_apply_pending"):
        # Never run git checkout on B-route repos!
        return
    tasks_dir = root / ".taskmaster" / "tasks"
    tasks_json = tasks_dir / "tasks.json"
    tasks_back = tasks_dir / "tasks_back.json"
    tasks_gameplay = tasks_dir / "tasks_gameplay.json"
    if not m._is_example_task_fixture_payload(tasks_json, tasks_back, tasks_gameplay):
        return
    rels = [
        ".taskmaster/tasks/tasks.json",
        ".taskmaster/tasks/tasks_back.json",
        ".taskmaster/tasks/tasks_gameplay.json",
    ]
    m.subprocess.run(["git", "checkout", "--", *rels], cwd=str(root), check=False, capture_output=True, text=True)


def _collect_metrics(m, steps: list[StepResult]) -> dict[str, Any]:
    metrics: dict[str, Any] = {}
    tests_step = next((s for s in steps if s.name == "tests-all"), None)
    tests_log = Path(tests_step.log) if (tests_step and tests_step.log) else None
    reuse = (tests_step.details or {}) if tests_step else {}
    source = reuse.get("source_summary_file") if reuse.get("reused") else None
    unit = m.collect_unit_metrics(
        source_summary=Path(source) if source else None,
        source_run_id=str(reuse.get("source_run_id") or "") if source else "",
        tests_all_log=tests_log,
        fallback_unit_dir=(m.repo_root() / "logs" / "unit" / m.today_str()),
    )
    if unit:
        metrics["unit"] = unit

    perf_step = next((s for s in steps if s.name == "perf-budget" and isinstance(s.details, dict)), None)
    if perf_step and isinstance(perf_step.details, dict):
        metrics["perf"] = perf_step.details
    return metrics


def _task_test_refs(m, triplet: Any) -> list[str]:
    refs: list[str] = []
    for view in (triplet.back, triplet.gameplay):
        if not isinstance(view, dict):
            continue
        value = view.get("test_refs")
        if not isinstance(value, list):
            continue
        for item in value:
            text = str(item or "").strip()
            if text and text not in refs:
                refs.append(text)
    return refs


def _task_chapter_refs(m, triplet: Any) -> list[str]:
    refs: list[str] = []
    for value in triplet.arch_refs():
        text = str(value or "").strip()
        if text and text not in refs:
            refs.append(text)
    for view in (triplet.back, triplet.gameplay):
        if not isinstance(view, dict):
            continue
        chapter_refs = view.get("chapter_refs")
        if not isinstance(chapter_refs, list):
            continue
        for value in chapter_refs:
            text = str(value or "").strip()
            if text and text not in refs:
                refs.append(text)
    return refs
