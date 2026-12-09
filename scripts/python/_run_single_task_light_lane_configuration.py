"""Resolve task selection, configuration and timeouts."""

from __future__ import annotations

from pathlib import Path


def _repo_root(m) -> Path:
    return m.Path(m.__file__).resolve().parents[2]


def _today(m) -> str:
    return m.dt.date.today().strftime("%Y-%m-%d")


def _default_out_dir(m, root: Path) -> Path:
    return root / "logs" / "ci" / m._today() / "single-task-light-lane-v2"


def _relative_to_root(m, root: Path, path: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")
    except Exception:
        return str(path).replace("\\", "/")


def _parse_task_ids_csv(m, raw: str) -> list[int]:
    out: list[int] = []
    for token in str(raw or "").split(","):
        value = token.strip()
        if not value.isdigit():
            continue
        task_id = int(value)
        if task_id > 0:
            out.append(task_id)
    return sorted(set(out))


def _taskmaster_tasks_path(m, root: Path) -> Path:
    candidates = [
        root / ".taskmaster" / "tasks" / "tasks.json",
        root / "examples" / "taskmaster" / "tasks.json",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def _load_master_task_ids(m, root: Path) -> list[int]:
    task_ids: list[int] = []
    for item in m._load_master_tasks(root):
        raw = str(item.get("id") or "").strip()
        if raw.isdigit():
            task_ids.append(int(raw))
    return sorted(set(task_ids))


def _load_in_progress_task_ids(m, root: Path) -> list[int]:
    task_ids: list[int] = []
    for item in m._load_master_tasks(root):
        raw_id = str(item.get("id") or "").strip()
        if not raw_id.isdigit():
            continue
        status = str(item.get("status") or "").strip().lower().replace("-", "_")
        if status in {"in_progress", "active", "working"}:
            task_ids.append(int(raw_id))
    return sorted(set(task_ids))


def _profile_step_llm_timeout_sec(m, root: Path, *, step_name: str, delivery_profile: str) -> int:
    if step_name == "preflight_extract_guard":
        return 60
    profile = m._delivery_profile_defaults(root, delivery_profile)
    if step_name == "extract":
        llm_obligations = profile.get("llm_obligations") or {}
        return int(llm_obligations.get("timeout_sec", 240) or 240)
    if step_name in {"align", "coverage", "semantic_gate"}:
        llm_semantic_gate_all = profile.get("llm_semantic_gate_all") or {}
        return int(llm_semantic_gate_all.get("timeout_sec", 480) or 480)
    return m._FILL_REFS_TIMEOUT_SEC


def _resolve_step_timeout_sec(m,
    step_name: str,
    *,
    delivery_profile: str,
    explicit_timeout_sec: int | None,
    llm_timeout_sec: int | None = None,
    root: Path | None = None,
) -> int:
    if explicit_timeout_sec is not None:
        return max(1, int(explicit_timeout_sec))
    inner_timeout = max(
        1,
        int(
            llm_timeout_sec
            if llm_timeout_sec is not None
            else m._profile_step_llm_timeout_sec(root or m._repo_root(), step_name=step_name, delivery_profile=delivery_profile)
        ),
    )
    return inner_timeout + m._TIMEOUT_BUFFER_SEC


def _step_supports_inner_timeout(m, step_name: str) -> bool:
    return step_name in {
        "extract",
        "align",
        "coverage",
        "semantic_gate",
        "fill_refs_dry",
        "fill_refs_write",
        "fill_refs_verify",
    }


def _replace_or_append_timeout_arg(m, cmd: list[str], *, timeout_sec: int) -> list[str]:
    updated: list[str] = []
    idx = 0
    replaced = False
    while idx < len(cmd):
        part = cmd[idx]
        if part == "--timeout-sec":
            updated.extend(["--timeout-sec", str(int(timeout_sec))])
            idx += 2
            replaced = True
            continue
        updated.append(part)
        idx += 1
    if not replaced:
        updated.extend(["--timeout-sec", str(int(timeout_sec))])
    return updated


def _retry_inner_timeout_sec(m,
    step_name: str,
    *,
    delivery_profile: str,
    llm_timeout_sec: int | None,
    root: Path,
) -> int:
    base_inner = max(
        1,
        int(
            llm_timeout_sec
            if llm_timeout_sec is not None
            else m._profile_step_llm_timeout_sec(root, step_name=step_name, delivery_profile=delivery_profile)
        ),
    )
    return max(base_inner + m._RETRY_TIMEOUT_BOOST_SEC, int(base_inner * 2))
