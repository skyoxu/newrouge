"""Inspect a run and combine validated evidence into a recommendation."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from types import SimpleNamespace


def _read_inspection_inputs(m, repo_root, latest, kind, task_id, run_id):
    root = m.Path(repo_root).resolve()
    validation_errors: list[str] = []
    missing_artifacts: list[str] = []
    stale_latest = False
    incomplete_run = False

    latest_path = m._resolve_latest_path(root, latest=latest, kind=kind, task_id=task_id, run_id=run_id)
    latest_payload: dict[str, Any] = {}
    detected_kind = str(kind or "").strip().lower() or "pipeline"
    try:
        latest_payload = m._load_json(latest_path)
        detected_kind = m._detect_kind(latest_path=latest_path, latest_payload=latest_payload, requested_kind=kind)
        m._validate_latest(detected_kind, latest_payload)
    except FileNotFoundError:
        raise
    except (OSError, ValueError, m.json.JSONDecodeError, m.ArtifactSchemaError) as exc:
        validation_errors.append(f"latest: {exc}")

    artifact_root, out_dir = m._resolve_artifact_root(root, latest_path, latest_payload, detected_kind)
    if out_dir is None or not out_dir.exists():
        stale_latest = True

    sidecar_paths = m._sidecar_paths(artifact_root, detected_kind, latest_payload, out_dir)
    summary, execution_context, repair_guide = m._collect_sidecars(
        kind=detected_kind,
        sidecar_paths=sidecar_paths,
        validation_errors=validation_errors,
        missing_artifacts=missing_artifacts,
    )

    latest_status = str(latest_payload.get("status") or "").strip()
    summary_status = str(summary.get("status") or latest_status or "").strip()
    repair_status = str(repair_guide.get("status") or "").strip()
    failed_step = str(summary.get("failed_step") or execution_context.get("failed_step") or repair_guide.get("failed_step") or "").strip()
    run_id_text = str(latest_payload.get("run_id") or summary.get("run_id") or execution_context.get("run_id") or run_id or "").strip()
    run_type = m.derive_pipeline_run_type(summary if isinstance(summary, dict) else {})
    has_run_completed = m._has_run_completed_event(run_events_path=sidecar_paths.get("run_events"), run_id=run_id_text)
    if detected_kind == "pipeline" and latest_status == "ok":
        incomplete_run = (not has_run_completed) or (str(run_type).strip().lower() == "planned-only" and has_run_completed)
    return SimpleNamespace(
        root=root,
        latest_path=latest_path,
        detected_kind=detected_kind,
        latest_payload=latest_payload,
        artifact_root=artifact_root,
        out_dir=out_dir,
        sidecar_paths=sidecar_paths,
        summary=summary,
        execution_context=execution_context,
        repair_guide=repair_guide,
        latest_status=latest_status,
        summary_status=summary_status,
        repair_status=repair_status,
        failed_step=failed_step,
        run_id_text=run_id_text,
        validation_errors=validation_errors,
        missing_artifacts=missing_artifacts,
        stale_latest=stale_latest,
        incomplete_run=incomplete_run,
    )


def _classify_inspection(m, data, task_id):
    failure = m.classify_run_failure(
        latest_status=data.latest_status,
        summary_status=data.summary_status,
        repair_status=data.repair_status,
        failed_step=data.failed_step,
        validation_errors=data.validation_errors,
        missing_artifacts=data.missing_artifacts,
        stale_latest=data.stale_latest,
        incomplete_run=data.incomplete_run,
    )
    recent_failure_summary = (
        m.collect_recent_failure_summary(
            task_id=str(data.latest_payload.get("task_id") or data.summary.get("task_id") or data.execution_context.get("task_id") or task_id or "").strip(),
            delivery_profile=str(data.execution_context.get("delivery_profile") or "").strip(),
            security_profile=str(data.execution_context.get("security_profile") or "").strip(),
            root=data.artifact_root,
            limit=3,
        )
        if data.detected_kind == "pipeline"
        else {}
    )
    approval = m._resolve_approval(out_dir=data.out_dir, execution_context=data.execution_context, repair_guide=data.repair_guide)
    return failure, recent_failure_summary, approval



def _inspection_payload(m, data, failure, recent_failure_summary, approval, task_id, run_id):
    status = "aborted" if failure["code"] == "aborted" else ("ok" if failure["code"] == "ok" else "fail")
    payload = {
        "kind": "pipeline" if data.detected_kind == "pipeline" else "local-hard-checks",
        "status": status,
        "task_id": str(data.latest_payload.get("task_id") or data.summary.get("task_id") or data.execution_context.get("task_id") or task_id or "").strip(),
        "run_id": str(data.latest_payload.get("run_id") or data.summary.get("run_id") or data.execution_context.get("run_id") or run_id or "").strip(),
        "latest_status": data.latest_status,
        "summary_status": data.summary_status,
        "repair_status": data.repair_status or "unknown",
        "failed_step": data.failed_step,
        "failure": failure,
        "validation_errors": data.validation_errors,
        "missing_artifacts": data.missing_artifacts,
        "stale_latest": data.stale_latest,
        "incomplete_run": data.incomplete_run,
        "recent_failure_summary": recent_failure_summary,
        "approval": approval,
        "latest_summary_signals": m._extract_latest_summary_signals(
            latest_payload=data.latest_payload,
            latest_path=data.latest_path,
            summary_payload=data.summary,
            summary_path=data.sidecar_paths.get("summary"),
            execution_context_payload=data.execution_context,
            run_events_path=data.sidecar_paths.get("run_events"),
            run_id=data.run_id_text,
        ),
        "run_event_summary": m._summarize_run_events(data.sidecar_paths.get("run_events")),
        "paths": {
            "latest": m._to_posix(data.root, data.latest_path),
            "out_dir": m._to_posix(data.root, data.out_dir),
            "summary": m._to_posix(data.root, data.sidecar_paths.get("summary")),
            "execution_context": m._to_posix(data.root, data.sidecar_paths.get("execution_context")),
            "repair_guide": m._to_posix(data.root, data.sidecar_paths.get("repair_guide")),
            "repair_guide_md": m._to_posix(data.root, data.sidecar_paths.get("repair_guide_md")),
            "run_events": m._to_posix(data.root, data.sidecar_paths.get("run_events")),
        },
    }
    payload.update(m.extract_bottleneck_fields(data.summary))
    payload["chapter6_hints"] = m._derive_chapter6_hints(
        failure=failure,
        latest_summary_signals=payload["latest_summary_signals"],
        recent_failure_summary=recent_failure_summary,
        approval=approval,
    )
    if data.detected_kind == "pipeline":
        if not str((payload.get("latest_summary_signals") or {}).get("failure_kind") or "").strip():
            payload["latest_summary_signals"]["failure_kind"] = str(failure.get("code") or "").strip()
    elif not str((payload.get("latest_summary_signals") or {}).get("failure_kind") or "").strip():
        payload["latest_summary_signals"].pop("failure_kind", None)
    return payload



def _add_recommendations(m, data, payload, failure, approval):
    summary_candidate_commands = data.summary.get("candidate_commands") if isinstance(data.summary.get("candidate_commands"), dict) else {}
    repair_action, repair_why, repair_command = m._repair_guide_recommendation(data.repair_guide)
    if data.detected_kind == "local-hard-checks":
        payload["candidate_commands"] = m._merge_candidate_commands(
            m._local_hard_check_candidate_commands(
                latest=payload["paths"]["latest"],
                run_id=payload["run_id"],
                repair_guide=data.repair_guide,
            ),
            summary_candidate_commands,
        )
        (
            payload["recommended_action"],
            payload["recommended_action_why"],
            payload["forbidden_commands"],
            payload["recommended_command"],
        ) = m._local_hard_check_recommendation(
            failure=failure,
            repair_guide=data.repair_guide,
            candidate_commands=payload["candidate_commands"],
        )
    else:
        payload["recommended_action"] = str(data.summary.get("recommended_action") or payload["chapter6_hints"].get("next_action") or "").strip()
        if not str(payload.get("recommended_action") or "").strip():
            payload["recommended_action"] = repair_action
        payload["candidate_commands"] = m._merge_candidate_commands(
            m.build_candidate_commands(payload["task_id"], payload["paths"]["latest"]),
            summary_candidate_commands,
        )
        payload["recommended_command"] = str(data.summary.get("recommended_command") or "").strip() or repair_command or m.build_recommended_command(
            payload["recommended_action"],
            payload["candidate_commands"],
            payload["chapter6_hints"],
            approval,
        )
        summary_forbidden_commands = [str(item).strip() for item in list(data.summary.get("forbidden_commands") or []) if str(item).strip()]
        payload["forbidden_commands"] = summary_forbidden_commands or m.build_forbidden_commands(
            recommended_action=payload["recommended_action"],
            commands=payload["candidate_commands"],
            chapter6_hints=payload["chapter6_hints"],
            approval=approval,
        )
        payload["recommended_action_why"] = m._derive_recommended_action_why(
            failure=failure,
            chapter6_hints=payload["chapter6_hints"],
            latest_summary_signals=payload["latest_summary_signals"],
            approval=approval,
        )
        if not str(data.summary.get("recommended_action") or "").strip() and repair_action and repair_why:
            payload["recommended_action_why"] = repair_why
        inspected_tid = str(payload.get("task_id") or "").strip()

        m._apply_live_recovery_recommendation(data.artifact_root, inspected_tid, data.out_dir, failure, payload)


def inspect_run_artifacts(
    m,
    *,
    repo_root: Path,
    latest: str,
    kind: str,
    task_id: str,
    run_id: str,
) -> tuple[int, dict[str, Any]]:
    data = _read_inspection_inputs(m, repo_root, latest, kind, task_id, run_id)
    failure, recent_failure_summary, approval = _classify_inspection(m, data, task_id)
    payload = _inspection_payload(m, data, failure, recent_failure_summary, approval, task_id, run_id)
    _add_recommendations(m, data, payload, failure, approval)
    return (0 if failure["code"] == "ok" else 1), payload
