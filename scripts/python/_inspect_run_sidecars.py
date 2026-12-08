"""Inspect sidecars, recent signals, and operator approval."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _sidecar_paths(
    m,
    root: Path,
    kind: str,
    latest_payload: dict[str, Any],
    out_dir: Path | None,
) -> dict[str, Path | None]:
    defaults = m._default_sidecar_paths(root, kind, out_dir)
    if kind == "local-hard-checks":
        return {
            "summary": m._resolve_path(root, latest_payload.get("summary_path")) or defaults["summary"],
            "execution_context": m._resolve_path(root, latest_payload.get("execution_context_path")) or defaults["execution_context"],
            "repair_guide": m._resolve_path(root, latest_payload.get("repair_guide_json_path")) or defaults["repair_guide"],
            "repair_guide_md": m._resolve_path(root, latest_payload.get("repair_guide_md_path")) or defaults["repair_guide_md"],
            "run_events": m._resolve_path(root, latest_payload.get("run_events_path")) or defaults["run_events"],
        }
    return {
        "summary": m._resolve_path(root, latest_payload.get("summary_path")) or defaults["summary"],
        "execution_context": m._resolve_path(root, latest_payload.get("execution_context_path")) or defaults["execution_context"],
        "repair_guide": m._resolve_path(root, latest_payload.get("repair_guide_json_path")) or defaults["repair_guide"],
        "repair_guide_md": m._resolve_path(root, latest_payload.get("repair_guide_md_path")) or defaults["repair_guide_md"],
        "run_events": m._resolve_path(root, latest_payload.get("run_events_path")) or defaults["run_events"],
    }


def _has_run_completed_event(m, *, run_events_path: Path | None, run_id: str) -> bool:
    for payload in m._load_jsonl_soft(run_events_path):
        if str(payload.get("event") or "").strip() != "run_completed":
            continue
        event_run_id = str(payload.get("run_id") or "").strip()
        if event_run_id and run_id and event_run_id != run_id:
            continue
        return True
    return False


def _summarize_run_events(m, run_events_path: Path | None) -> dict[str, Any]:
    events = m._load_jsonl_soft(run_events_path)
    if not events:
        return {}
    latest_event = events[-1]
    turn_ids = [str(item.get("turn_id") or "").strip() for item in events if str(item.get("turn_id") or "").strip()]
    latest_turn_seq = max(int(item.get("turn_seq") or 1) for item in events)
    latest_turn_events = [item for item in events if int(item.get("turn_seq") or 1) == latest_turn_seq]
    latest_turn_id = str((latest_turn_events[-1] if latest_turn_events else latest_event).get("turn_id") or "").strip()
    return {
        "event_count": len(events),
        "turn_count": len(set(turn_ids)),
        "latest_turn_id": latest_turn_id,
        "latest_turn_seq": latest_turn_seq,
        "latest_event": str(latest_event.get("event") or "").strip(),
    }


def _resolve_artifact_root(
    m,
    root: Path,
    latest_path: Path,
    latest_payload: dict[str, Any],
    kind: str,
) -> tuple[Path, Path | None]:
    out_dir_key = "out_dir" if kind == "local-hard-checks" else "latest_out_dir"
    candidate_roots = [root]
    bundle_root = m._bundle_root_from_latest(latest_path)
    if bundle_root is not None and bundle_root not in candidate_roots:
        candidate_roots.append(bundle_root)

    for candidate_root in candidate_roots:
        out_dir = m._resolve_path(candidate_root, latest_payload.get(out_dir_key))
        if out_dir is not None and out_dir.exists():
            return candidate_root, out_dir
    return candidate_roots[0], m._resolve_path(candidate_roots[0], latest_payload.get(out_dir_key))


def _collect_sidecars(
    m,
    *,
    kind: str,
    sidecar_paths: dict[str, Path | None],
    validation_errors: list[str],
    missing_artifacts: list[str],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    loaded: dict[str, dict[str, Any]] = {}
    for key in ("summary", "execution_context", "repair_guide"):
        path = sidecar_paths.get(key)
        if path is None or not path.exists():
            missing_artifacts.append(key)
            continue
        try:
            payload = m._normalize_sidecar_payload(kind=kind, key=key, payload=m._load_json(path))
            if key == "summary":
                m._validate_summary(kind, payload)
            elif key == "execution_context":
                m._validate_execution_context(kind, payload)
            else:
                m._validate_repair_guide(kind, payload)
            loaded[key] = payload
        except (OSError, ValueError, m.json.JSONDecodeError, m.SummarySchemaError, m.ArtifactSchemaError) as exc:
            validation_errors.append(f"{key}: {exc}")
    return loaded.get("summary", {}), loaded.get("execution_context", {}), loaded.get("repair_guide", {})


def _extract_latest_summary_signals(
    m,
    *,
    latest_payload: dict[str, Any],
    latest_path: Path,
    summary_payload: dict[str, Any],
    summary_path: Path | None,
    execution_context_payload: dict[str, Any],
    run_events_path: Path | None,
    run_id: str,
) -> dict[str, Any]:
    raw_summary_payload = m._normalize_legacy_pipeline_summary(m._load_json_soft(summary_path))
    raw_latest_payload = m._load_json_soft(latest_path)
    source = dict(summary_payload or raw_summary_payload or raw_latest_payload or latest_payload)
    run_type = str(source.get("run_type") or "").strip() or m.derive_pipeline_run_type(source)
    has_run_completed = m._has_run_completed_event(run_events_path=run_events_path, run_id=run_id)
    reason = str(source.get("reason") or "").strip()
    if str(run_type).strip().lower() == "planned-only" and has_run_completed and str(reason or "").strip().lower() in {"", "in_progress", "dry_run", "dry-run", "pipeline_clean"}:
        reason = "planned_only_incomplete"
    diagnostics: dict[str, Any] = {}
    for candidate in (
        execution_context_payload,
        latest_payload,
        raw_latest_payload,
        raw_summary_payload,
        summary_payload,
    ):
        if not isinstance(candidate, dict):
            continue
        payload_diagnostics = candidate.get("diagnostics")
        if isinstance(payload_diagnostics, dict) and payload_diagnostics:
            diagnostics.update(payload_diagnostics)
    artifact_integrity = diagnostics.get("artifact_integrity") if isinstance(diagnostics.get("artifact_integrity"), dict) else {}
    artifact_integrity_kind = str(artifact_integrity.get("kind") or "").strip()
    if not artifact_integrity_kind and str(run_type).strip().lower() == "planned-only" and has_run_completed:
        artifact_integrity_kind = "planned_only_incomplete"
    return {
        "reason": reason,
        "run_type": run_type,
        "reuse_mode": str(source.get("reuse_mode") or "").strip(),
        "failure_kind": str(
            execution_context_payload.get("failure_kind")
            or summary_payload.get("failure_kind")
            or raw_summary_payload.get("failure_kind")
            or raw_latest_payload.get("failure_kind")
            or latest_payload.get("failure_kind")
            or ""
        ).strip(),
        "artifact_integrity_kind": artifact_integrity_kind,
        "diagnostics_keys": sorted(str(key).strip() for key in diagnostics.keys() if str(key).strip()),
    }


def _resolve_approval(
    m,
    *,
    out_dir: Path | None,
    execution_context: dict[str, Any],
    repair_guide: dict[str, Any],
) -> dict[str, Any]:
    base_state = repair_guide.get("approval")
    if not isinstance(base_state, dict):
        base_state = execution_context.get("approval") if isinstance(execution_context.get("approval"), dict) else {}
    if out_dir is None:
        normalized = {
            "soft_gate": bool(base_state.get("soft_gate") or False),
            "required_action": str(base_state.get("required_action") or "").strip(),
            "status": str(base_state.get("status") or "not-needed").strip(),
            "decision": str(base_state.get("decision") or "").strip(),
            "reason": str(base_state.get("reason") or "").strip(),
            "request_id": str(base_state.get("request_id") or "").strip(),
            "request_path": str(base_state.get("request_path") or "").strip(),
            "response_path": str(base_state.get("response_path") or "").strip(),
            "recommended_action": str(base_state.get("recommended_action") or "continue").strip(),
            "allowed_actions": [str(item).strip() for item in list(base_state.get("allowed_actions") or []) if str(item).strip()],
            "blocked_actions": [str(item).strip() for item in list(base_state.get("blocked_actions") or []) if str(item).strip()],
        }
        return normalized
    return m.resolve_approval_state(out_dir=out_dir, approval_state=base_state)
