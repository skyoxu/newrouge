#!/usr/bin/env python3
"""Run initialization, abort handling, and Chapter 5/handoff persistence for run_review_pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _read_optional_handoff_identity(out_dir: Path) -> dict[str, Any] | None:
    source_handoff_path = out_dir / "impact-analysis-handoff.json"
    if not source_handoff_path.exists():
        return None
    try:
        loaded = json.loads(source_handoff_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return loaded if isinstance(loaded, dict) else None


def _init_resume_or_abort_run(
    *, args: Any, task_id: str, requested_run_id: str, pipe_mod: Any
) -> tuple[int | None, dict[str, Any]]:
    out_dir, summary, marathon_state = pipe_mod._load_source_run(task_id, (args.run_id or "").strip() or None)
    source_handoff_identity = _read_optional_handoff_identity(out_dir)
    source_execution_context = pipe_mod._read_execution_context(out_dir)
    if args.resume:
        if not args.abort:
            import _b_route_chapter6_recovery as _ch6_recovery

            resume_rec = _ch6_recovery.evaluate_chapter6_recovery(
                pipe_mod.repo_root(),
                task_id,
                run_dir=out_dir,
                operation="resume",
                recommendation_only=False,
                consumer="run_review_pipeline",
                enforce_durable_stop_loss=not bool(args.allow_full_rerun or args.allow_repeat_deterministic_failures),
            )
            if not resume_rec.get("legacy_a_passthrough") and not resume_rec.get("ok"):
                if pipe_mod._maybe_block_on_disguised_defect(
                    task_id,
                    run_dir=out_dir,
                    recovery_result=resume_rec,
                    fix_through=str(getattr(args, "fix_through", "") or "P1"),
                ):
                    return 12, {}
                print(_ch6_recovery.format_recovery_block_message("sc-review-pipeline", resume_rec))
                return 12, {}
        blocked, message = pipe_mod._enforce_approval_contract(
            action="resume",
            source_out_dir=out_dir,
            source_execution_context=source_execution_context,
        )
        if blocked:
            print(f"[sc-review-pipeline] ERROR: {message}")
            return 2, {}
    run_id = str(summary.get("run_id") or "").strip() or requested_run_id
    eff_requested = str(summary.get("requested_run_id") or run_id).strip() or run_id
    return None, {
        "out_dir": out_dir,
        "run_id": run_id,
        "requested_run_id": eff_requested,
        "summary": summary,
        "marathon_state": marathon_state,
        "source_out_dir": None,
        "source_execution_context": source_execution_context,
        "source_handoff_identity": source_handoff_identity,
    }


def _init_fork_run(
    *, args: Any, task_id: str, requested_run_id: str, pipe_mod: Any
) -> tuple[int | None, dict[str, Any]]:
    source_out_dir, source_summary, source_state = pipe_mod._load_source_run(
        task_id, (args.fork_from_run_id or "").strip() or None
    )
    if not args.abort:
        import _b_route_chapter6_recovery as _ch6_recovery

        fork_rec = _ch6_recovery.evaluate_chapter6_recovery(
            pipe_mod.repo_root(),
            task_id,
            run_dir=source_out_dir,
            operation="fork",
            recommendation_only=False,
            consumer="run_review_pipeline",
            enforce_durable_stop_loss=not bool(args.allow_full_rerun or args.allow_repeat_deterministic_failures),
        )
        if not fork_rec.get("legacy_a_passthrough") and not fork_rec.get("ok"):
            if pipe_mod._maybe_block_on_disguised_defect(
                task_id,
                run_dir=source_out_dir,
                recovery_result=fork_rec,
                fix_through=str(getattr(args, "fix_through", "") or "P1"),
            ):
                return 12, {}
            print(_ch6_recovery.format_recovery_block_message("sc-review-pipeline", fork_rec))
            return 12, {}
    source_handoff_identity = _read_optional_handoff_identity(source_out_dir)
    source_execution_context = pipe_mod._read_execution_context(source_out_dir)
    blocked, message = pipe_mod._enforce_approval_contract(
        action="fork",
        source_out_dir=source_out_dir,
        source_execution_context=source_execution_context,
    )
    if blocked:
        print(f"[sc-review-pipeline] ERROR: {message}")
        return 2, {}
    source_delivery_profile, _source_security_profile = pipe_mod._resolve_pipeline_profiles(
        requested_delivery_profile=args.delivery_profile,
        requested_security_profile=args.security_profile,
        source_execution_context=source_execution_context,
        inherit_from_source=True,
    )
    source_pipeline_defaults = pipe_mod.profile_review_pipeline_defaults(source_delivery_profile)
    source_max_step_retries = int(
        args.max_step_retries if args.max_step_retries is not None else source_pipeline_defaults.get("max_step_retries", 0)
    )
    run_id, out_dir = pipe_mod._allocate_out_dir(
        task_id,
        requested_run_id,
        force_new_run_id=bool(args.force_new_run_id),
        allow_overwrite=bool(args.allow_overwrite),
    )
    summary, marathon_state = pipe_mod.build_forked_state(
        source_out_dir=source_out_dir,
        source_summary=source_summary,
        source_state=source_state,
        new_run_id=run_id,
        requested_run_id=requested_run_id,
        max_step_retries=source_max_step_retries,
        max_wall_time_sec=args.max_wall_time_sec,
    )
    return None, {
        "out_dir": out_dir,
        "run_id": run_id,
        "requested_run_id": requested_run_id,
        "summary": summary,
        "marathon_state": marathon_state,
        "source_out_dir": source_out_dir,
        "source_execution_context": source_execution_context,
        "source_handoff_identity": source_handoff_identity,
    }


def _init_fresh_run(
    *, args: Any, task_id: str, requested_run_id: str, pipe_mod: Any
) -> tuple[int | None, dict[str, Any]]:
    import _b_route_chapter6_recovery as _ch6_recovery

    allow_sl_override = bool(args.allow_full_rerun or args.allow_repeat_deterministic_failures)
    fresh_rec = _ch6_recovery.evaluate_chapter6_recovery(
        pipe_mod.repo_root(),
        task_id,
        run_dir=None,
        operation="implement",
        recommendation_only=False,
        consumer="run_review_pipeline",
        enforce_durable_stop_loss=not allow_sl_override,
    )
    if not fresh_rec.get("legacy_a_passthrough") and (
        not fresh_rec.get("ok") or (fresh_rec.get("stop_loss_active") and not allow_sl_override)
    ):
        if pipe_mod._maybe_block_on_disguised_defect(
            task_id,
            run_dir=None,
            recovery_result=fresh_rec,
            fix_through=str(getattr(args, "fix_through", "") or "P1"),
        ):
            return 12, {}
        print(_ch6_recovery.format_recovery_block_message("sc-review-pipeline", fresh_rec))
        return 12, {}
    run_id, out_dir = pipe_mod._allocate_out_dir(
        task_id,
        requested_run_id,
        force_new_run_id=bool(args.force_new_run_id),
        allow_overwrite=bool(args.allow_overwrite),
    )
    summary = {
        "cmd": "sc-review-pipeline",
        "task_id": task_id,
        "requested_run_id": requested_run_id,
        "run_id": run_id,
        "allow_overwrite": bool(args.allow_overwrite),
        "force_new_run_id": bool(args.force_new_run_id),
        "status": "ok",
        "steps": [],
        "started_at_utc": pipe_mod._utc_now_iso(),
        "finished_at_utc": "",
        "elapsed_sec": 0,
        "run_type": "planned-only",
        "reason": "in_progress",
        "reuse_mode": "none",
    }
    source_execution_context = (
        None if bool(args.reselect_profile) else pipe_mod._load_latest_task_execution_context(task_id)
    )
    return None, {
        "out_dir": out_dir,
        "run_id": run_id,
        "requested_run_id": requested_run_id,
        "summary": summary,
        "marathon_state": None,
        "source_out_dir": None,
        "source_execution_context": source_execution_context,
        "source_handoff_identity": None,
    }


def initialize_pipeline_run(
    *, args: Any, task_id: str, requested_run_id: str, pipe_mod: Any
) -> tuple[int | None, dict[str, Any]]:
    try:
        if args.resume or args.abort:
            return _init_resume_or_abort_run(
                args=args, task_id=task_id, requested_run_id=requested_run_id, pipe_mod=pipe_mod
            )
        if args.fork:
            return _init_fork_run(
                args=args, task_id=task_id, requested_run_id=requested_run_id, pipe_mod=pipe_mod
            )
        return _init_fresh_run(
            args=args, task_id=task_id, requested_run_id=requested_run_id, pipe_mod=pipe_mod
        )
    except FileExistsError:
        print(
            "[sc-review-pipeline] ERROR: output directory already exists for this task/run_id. "
            "Use a new --run-id, --force-new-run-id, or pass --allow-overwrite."
        )
        return 2, {}
    except RuntimeError as exc:
        print(f"[sc-review-pipeline] ERROR: {exc}")
        return 2, {}
    except FileNotFoundError:
        print("[sc-review-pipeline] ERROR: no existing pipeline run found for resume/abort/fork.")
        return 2, {}


def handle_abort_request(
    *, args: Any, run_ctx: dict[str, Any], task_id: str, readiness_reason: str, pipe_mod: Any
) -> int:
    try:
        delivery_profile, security_profile = pipe_mod._resolve_pipeline_profiles(
            requested_delivery_profile=args.delivery_profile,
            requested_security_profile=args.security_profile,
            source_execution_context=run_ctx["source_execution_context"],
            inherit_from_source=True,
            allow_profile_reselect=False,
        )
    except RuntimeError as exc:
        print(f"[sc-review-pipeline] ERROR: {exc}")
        return 2
    out_dir = run_ctx["out_dir"]
    run_id = run_ctx["run_id"]
    marathon_state = run_ctx["marathon_state"]
    current_turn_seq = max(1, int((marathon_state or {}).get("resume_count") or 1))
    current_turn_id = pipe_mod.build_turn_id(run_id=run_id, turn_seq=current_turn_seq)
    pipe_mod.append_run_event(
        out_dir=out_dir,
        event="run_aborted",
        task_id=task_id,
        run_id=run_id,
        turn_id=current_turn_id,
        turn_seq=current_turn_seq,
        delivery_profile=delivery_profile,
        security_profile=security_profile,
        status="aborted",
        details={"reason": "operator_requested", "chapter5_readiness": readiness_reason},
    )
    abort_state = marathon_state
    if not isinstance(abort_state, dict):
        abort_state = pipe_mod.build_initial_state(
            task_id=task_id,
            run_id=run_id,
            requested_run_id=run_ctx["requested_run_id"],
            max_step_retries=0,
            max_wall_time_sec=int(args.max_wall_time_sec or 0),
            summary=run_ctx["summary"],
            resume_count=1,
        )
    pipe_mod.save_marathon_state(out_dir, pipe_mod.mark_aborted(abort_state, reason="operator_requested"))
    pipe_mod._write_latest_index(task_id=task_id, run_id=run_id, out_dir=out_dir, status="aborted")
    pipe_mod._write_active_task_sidecar(task_id=task_id, run_id=run_id, out_dir=out_dir, status="aborted")
    print(f"SC_REVIEW_PIPELINE status=aborted out={out_dir}")
    return 0


def persist_chapter5_evidence(
    *, args: Any, task_id: str, out_dir: Path, summary: dict[str, Any],
    readiness_payload: dict[str, Any], pipe_mod: Any,
) -> tuple[int | None, Path]:
    reconciliation_path = pipe_mod.reconciliation_path_for_task(pipe_mod.repo_root(), task_id)
    try:
        reconciliation_payload = json.loads(reconciliation_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[sc-review-pipeline] ERROR: chapter5_reconciliation: cannot read validated evidence: {exc}")
        return 12, out_dir / "chapter5-semantic-evidence.json"
    findings = reconciliation_payload.get("findings", [])
    evidence = {
        "schema_version": "newrouge.review-chapter5-semantic-evidence.v1",
        "task_id": task_id,
        "readiness": readiness_payload.get("readiness"),
        "closure_allowed": readiness_payload.get("closure_allowed"),
        "source_revision": readiness_payload.get("source_revision"),
        "extraction_b_snapshot_id": readiness_payload.get("extraction_b_snapshot_id"),
        "reconciliation_sha256": readiness_payload.get("reconciliation_sha256"),
        "reconciliation_summary": reconciliation_payload.get("summary", {}),
        "acceptance_coverage": reconciliation_payload.get("acceptance_coverage", {}),
        "acceptance_findings": [row for row in findings if isinstance(row, dict) and row.get("finding_type") == "acceptance"],
        "global_semantic_findings": [
            row for row in findings
            if isinstance(row, dict) and row.get("finding_type") in {"source_semantic", "semantic_sink", "task_claim"}
        ],
        "policy": {
            "requirement_authority": "read-only",
            "review_may_redefine_requirement": False,
            "semantic_conflict_route": "chapter5_or_source_owner",
        },
    }
    evidence_path = out_dir / "chapter5-semantic-evidence.json"
    if (args.resume or args.fork) and evidence_path.exists():
        try:
            prior_evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            prior_evidence = None
        if prior_evidence != evidence:
            print("[sc-review-pipeline] ERROR: chapter5_readiness: resume/fork semantic evidence mismatch")
            return 12, evidence_path
    else:
        try:
            pipe_mod.write_json(evidence_path, evidence)
        except OSError as exc:
            print(f"[sc-review-pipeline] ERROR: chapter5_reconciliation: cannot persist review evidence: {exc}")
            return 12, evidence_path
    summary["chapter5_semantic_evidence"] = {
        "path": str(evidence_path).replace("\\", "/"),
        "readiness": readiness_payload.get("readiness"),
        "reconciliation_sha256": readiness_payload.get("reconciliation_sha256"),
    }
    return None, evidence_path


def persist_handoff_identity(
    *, args: Any, out_dir: Path, handoff: Any, source_handoff_identity: dict[str, Any] | None
) -> int | None:
    if handoff is None or not handoff.ok or handoff.identity is None:
        return None
    if source_handoff_identity is not None and source_handoff_identity != handoff.identity:
        print("[sc-review-pipeline] ERROR: invalid_kcp_binding: resume/fork handoff identity mismatch")
        return 11
    identity_path = out_dir / "impact-analysis-handoff.json"
    if (args.resume or args.fork) and identity_path.exists():
        try:
            prior = json.loads(identity_path.read_text(encoding="utf-8"))
        except Exception:
            prior = None
        if prior != handoff.identity:
            print("[sc-review-pipeline] ERROR: invalid_kcp_binding: resume/fork handoff identity mismatch")
            return 11
        return None
    try:
        identity_path.parent.mkdir(parents=True, exist_ok=True)
        identity_path.write_text(
            json.dumps(handoff.identity, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        print(f"[sc-review-pipeline] ERROR: invalid_kcp_binding: cannot persist handoff identity: {exc}")
        return 11
    return None
