"""Resolve run indexes, artifact locations, and schema contracts."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _join_command(m, parts: list[str]) -> str:
    return " ".join(str(item).strip() for item in parts if str(item).strip())


def _local_hard_check_candidate_commands(
    m,
    *,
    latest: str,
    run_id: str,
    repair_guide: dict[str, Any],
) -> dict[str, str]:
    inspect_cmd = ["py", "-3", "scripts/python/dev_cli.py", "inspect-run", "--kind", "local-hard-checks"]
    latest_value = str(latest or "").strip()
    if latest_value:
        inspect_cmd += ["--latest", latest_value]

    rerun_cmd = [str(item).strip() for item in list(repair_guide.get("rerun_command") or []) if str(item).strip()]
    if not rerun_cmd:
        rerun_cmd = ["py", "-3", "scripts/python/dev_cli.py", "run-local-hard-checks"]
        run_id_value = str(run_id or "").strip()
        if run_id_value:
            rerun_cmd += ["--run-id", run_id_value]

    return {
        "inspect": m._join_command(inspect_cmd),
        "resume": "",
        "fork": "",
        "rerun": m._join_command(rerun_cmd),
        "needs_fix_fast": "",
        "inspect_failed_step": m._join_command(inspect_cmd),
    }


def _to_posix(m, root: Path, path: Path | None) -> str:
    if path is None:
        return ""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve()).replace("\\", "/")


def _load_json_soft(m, path: Path | None) -> dict[str, Any]:
    if path is None or not path.exists():
        return {}
    try:
        return m._load_json(path)
    except Exception:
        return {}


def _normalize_legacy_pipeline_summary(m, payload: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(payload)
    if str(normalized.get("cmd") or "").strip() != "sc-review-pipeline":
        return normalized

    status = str(normalized.get("status") or "").strip().lower()
    if not isinstance(normalized.get("elapsed_sec"), int) or int(normalized.get("elapsed_sec") or 0) < 0:
        normalized["elapsed_sec"] = max(0, int(normalized.get("elapsed_sec") or 0))
    if not str(normalized.get("started_at_utc") or "").strip():
        normalized["started_at_utc"] = "unknown"
    if not isinstance(normalized.get("finished_at_utc"), str):
        normalized["finished_at_utc"] = ""
    if not str(normalized.get("run_type") or "").strip():
        normalized["run_type"] = m.derive_pipeline_run_type(normalized)
    run_type = str(normalized.get("run_type") or "").strip().lower()
    current_reason = str(normalized.get("reason") or "").strip().lower()
    if run_type == "planned-only" and str(normalized.get("finished_at_utc") or "").strip() and current_reason in {"", "in_progress", "dry_run", "dry-run", "pipeline_clean"}:
        normalized["reason"] = "planned_only_incomplete"
    if not str(normalized.get("reason") or "").strip():
        if run_type == "planned-only" and str(normalized.get("finished_at_utc") or "").strip():
            normalized["reason"] = "planned_only_incomplete"
        elif status == "ok":
            normalized["reason"] = "pipeline_clean"
        elif status == "aborted":
            normalized["reason"] = "aborted"
        elif status == "running":
            normalized["reason"] = "in_progress"
        else:
            normalized["reason"] = "step_failed"
    if not str(normalized.get("reuse_mode") or "").strip():
        normalized["reuse_mode"] = "none"
    return normalized


def _normalize_sidecar_payload(m, *, kind: str, key: str, payload: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(payload)
    if kind == "pipeline" and key == "summary":
        normalized = m._normalize_legacy_pipeline_summary(normalized)
    return normalized


def _resolve_path(m, root: Path, raw_value: Any) -> Path | None:
    value = str(raw_value or "").strip()
    if not value:
        return None
    path = m.Path(value)
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def _bundle_root_from_latest(m, latest_path: Path) -> Path | None:
    parts = latest_path.resolve().parts
    lower_parts = [part.lower() for part in parts]
    for index in range(len(lower_parts) - 1):
        if lower_parts[index] == "logs" and lower_parts[index + 1] == "ci" and index > 0:
            return m.Path(*parts[:index]).resolve()
    return None


def _detect_kind(m, *, latest_path: Path, latest_payload: dict[str, Any], requested_kind: str) -> str:
    kind = str(requested_kind or "").strip().lower()
    if kind in {"pipeline", "local-hard-checks"}:
        return kind
    if str(latest_payload.get("cmd") or "").strip() == "local-hard-checks":
        return "local-hard-checks"
    if "out_dir" in latest_payload and "latest_out_dir" not in latest_payload:
        return "local-hard-checks"
    if "latest_out_dir" in latest_payload:
        return "pipeline"
    latest_name = latest_path.name.lower()
    if latest_name == "local-hard-checks-latest.json":
        return "local-hard-checks"
    return "pipeline"


def _latest_candidates(m, root: Path, *, kind: str, task_id: str, run_id: str) -> list[Path]:
    candidates: list[Path] = []
    ci_root = root / "logs" / "ci"
    if kind in {"", "pipeline"}:
        if task_id:
            candidates.extend(ci_root.glob(f"*/sc-review-pipeline-task-{task_id}/latest.json"))
        else:
            candidates.extend(ci_root.glob("*/sc-review-pipeline-task-*/latest.json"))
    if kind in {"", "local-hard-checks"}:
        candidates.extend(ci_root.glob("*/local-hard-checks-latest.json"))
    if run_id:
        filtered: list[Path] = []
        for path in candidates:
            try:
                payload = m._load_json(path)
            except Exception:
                continue
            if str(payload.get("run_id") or "").strip() == run_id:
                filtered.append(path)
        candidates = filtered
    unique_paths = {path.resolve() for path in candidates if path.is_file()}
    unique = sorted(
        unique_paths,
        key=lambda item: (m._latest_candidate_priority(root=root, latest_path=item), item.stat().st_mtime),
        reverse=True,
    )
    return unique


def _looks_like_dry_run_pipeline_summary(m, payload: dict[str, Any]) -> bool:
    if str(payload.get("cmd") or "").strip() != "sc-review-pipeline":
        return False
    if str(payload.get("run_type") or "").strip().lower() == "planned-only" and str(payload.get("reason") or "").strip().lower() == "planned_only_incomplete":
        return True
    if str(payload.get("reason") or "").strip().lower() not in {"in_progress", "dry_run", "dry-run"}:
        return False
    steps = payload.get("steps") if isinstance(payload.get("steps"), list) else []
    if not steps:
        return False
    seen_planned = False
    for step in steps:
        if not isinstance(step, dict):
            return False
        status = str(step.get("status") or "").strip().lower()
        if status == "planned":
            seen_planned = True
            continue
        if status == "skipped":
            continue
        return False
    return seen_planned


def _latest_candidate_priority(m, *, root: Path, latest_path: Path) -> int:
    try:
        latest_payload = m._load_json(latest_path)
    except Exception:
        return 0
    detected_kind = m._detect_kind(latest_path=latest_path, latest_payload=latest_payload, requested_kind="")
    artifact_root, out_dir = m._resolve_artifact_root(root, latest_path, latest_payload, detected_kind)
    sidecar_paths = m._sidecar_paths(artifact_root, detected_kind, latest_payload, out_dir)
    summary_payload = m._normalize_legacy_pipeline_summary(m._load_json_soft(sidecar_paths.get("summary")))
    if detected_kind == "pipeline" and m._looks_like_dry_run_pipeline_summary(summary_payload):
        return 0
    return 1


def _resolve_latest_path(m, root: Path, *, latest: str, kind: str, task_id: str, run_id: str) -> Path:
    explicit = str(latest or "").strip()
    if explicit:
        path = m.Path(explicit)
        if not path.is_absolute():
            path = root / path
        return path.resolve()
    candidates = m._latest_candidates(root, kind=kind, task_id=task_id, run_id=run_id)
    if not candidates:
        raise FileNotFoundError("No latest run index found. Pass --latest or provide enough filters.")
    return candidates[0]


def _validate_latest(m, kind: str, payload: dict[str, Any]) -> None:
    if kind == "local-hard-checks":
        m.validate_local_hard_checks_latest_index_payload(payload)
        return
    m.validate_pipeline_latest_index_payload(payload)


def _validate_execution_context(m, kind: str, payload: dict[str, Any]) -> None:
    if kind == "local-hard-checks":
        m.validate_local_hard_checks_execution_context_payload(payload)
        return
    m.validate_pipeline_execution_context_payload(payload)


def _validate_repair_guide(m, kind: str, payload: dict[str, Any]) -> None:
    if kind == "local-hard-checks":
        m.validate_local_hard_checks_repair_guide_payload(payload)
        return
    m.validate_pipeline_repair_guide_payload(payload)


def _validate_summary(m, kind: str, payload: dict[str, Any]) -> None:
    if kind == "local-hard-checks":
        m.validate_local_hard_checks_summary(payload)
        return
    m.validate_pipeline_summary(payload)


def _default_sidecar_paths(m, root: Path, kind: str, out_dir: Path | None) -> dict[str, Path | None]:
    if out_dir is None:
        return {"summary": None, "execution_context": None, "repair_guide": None, "repair_guide_md": None, "run_events": None}
    return {
        "summary": (out_dir / "summary.json").resolve(),
        "execution_context": (out_dir / "execution-context.json").resolve(),
        "repair_guide": (out_dir / "repair-guide.json").resolve(),
        "repair_guide_md": (out_dir / "repair-guide.md").resolve(),
        "run_events": (out_dir / "run-events.jsonl").resolve(),
    }
