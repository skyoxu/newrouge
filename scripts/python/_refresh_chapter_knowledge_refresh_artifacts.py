"""Write attempts and stable topology with existing rollback protection."""

from __future__ import annotations

from types import SimpleNamespace


def _finish_refresh(m, run, data, review, attempt, stable_input_hash, b_route_pure_ch5):
    local_status = "skipped"
    attempt_written = False
    stable_snapshot = m._snapshot_file(run.root / m.STABLE_PATH)
    chapter5_stable_snapshot = m._snapshot_file(run.root / m.CHAPTER5_STABLE_PATH)

    local = SimpleNamespace(local_status=local_status, attempt_written=attempt_written,
                            stable_snapshot=stable_snapshot, chapter5_stable_snapshot=chapter5_stable_snapshot)
    if run.refresh_local:
        error = _write_attempt(m, run, review, attempt, local)
        if error is not None:
            return error
        local.local_status = "attempt_refreshed"
        if review.semantic_triplet_closure_passed:
            error = _refresh_stable(m, run, data, review, attempt, local, stable_input_hash)
            if error is not None:
                return error
    stable_required = run.source in {"chapter3", "chapter5"} or run.write_planning or run.publish_if_eligible
    closure_passed = review.semantic_triplet_closure_passed and (
        local.local_status in {"stable_refreshed", "stable_reused"}
        if run.refresh_local
        else not stable_required
    )

    planning_status, error = _write_planning(m, run, data, attempt, local, closure_passed, b_route_pure_ch5)
    if error is not None:
        return error
    return _refresh_result(m, run, data, review, attempt, local, closure_passed, planning_status)


def _write_attempt(m, run, review, attempt, local):
    try:
        m.write_json(run.root / m.ATTEMPT_PATH, attempt)
        local.attempt_written = True
        m.write_json(run.root / m.LEGACY_ATTEMPT_PATH, attempt)
    except OSError as exc:
        return m._refresh_failure_summary(
            run.root,
            source=run.source,
            trigger_run_id=run.trigger_run_id,
            topology_revision=attempt.get("identity", {}).get("revision"),
            semantic_triplet_closure_passed=review.semantic_triplet_closure_passed,
            family="attempt_refresh_failed",
            reason=str(exc),
            attempt_written=local.attempt_written,
        )
    return None



def _refresh_stable(m, run, data, review, attempt, local, stable_input_hash):
    previous_chapter5_stable = (
        m.load_json(run.root / m.CHAPTER5_STABLE_PATH, {})
        if run.source == "chapter5"
        else {}
    )
    previous_stable_input_hash = (
        ((previous_chapter5_stable.get("chapter_run") or {}).get("stable_input_hash"))
        if isinstance(previous_chapter5_stable, dict)
        else None
    )
    if (
        run.source == "chapter5"
        and stable_input_hash
        and previous_stable_input_hash == stable_input_hash
    ):
        local.local_status = "stable_reused"
    else:
        stable = m.build_workspace_view(
            run.source, run.trigger_run_id, data.source_manifest, data.ledger, data.semantics, data.capabilities,
            review.effective_edges, data.candidates, review.report, run.triplet_status, "latest_successful",
            closure_passed_override=True,
            task_details_override=review.task_details_override,
            reconciliation=data.reconciliation if run.source == "chapter5" else None,
            readiness=data.readiness if run.source == "chapter5" else None,
        )
        if run.source == "chapter5" and stable_input_hash:
            stable.setdefault("chapter_run", {})["stable_input_hash"] = stable_input_hash
        try:
            m.write_json(run.root / m.STABLE_PATH, stable)
            if run.source == "chapter5":
                m.write_json(run.root / m.CHAPTER5_STABLE_PATH, stable)
        except OSError as exc:
            try:
                m._restore_file(run.root / m.STABLE_PATH, local.stable_snapshot)
                if run.source == "chapter5":
                    m._restore_file(run.root / m.CHAPTER5_STABLE_PATH, local.chapter5_stable_snapshot)
            except OSError:
                pass
            m._mark_attempt_refresh_failure(
                run.root, attempt, "stable_refresh_failed", str(exc)
            )
            return m._refresh_failure_summary(
                run.root,
                source=run.source,
                trigger_run_id=run.trigger_run_id,
                topology_revision=attempt.get("identity", {}).get("revision"),
                semantic_triplet_closure_passed=True,
                family="stable_refresh_failed",
                reason=str(exc),
                attempt_written=True,
            )
        local.local_status = "stable_refreshed"
    return None



def _write_planning(m, run, data, attempt, local, closure_passed, b_route_pure_ch5):
    planning_status = "not_requested"
    if run.write_planning:
        if not closure_passed:
            planning_status = "blocked_by_closure"
        elif b_route_pure_ch5 and any(
            not p.is_file() for p in (run.ledger_path, run.semantics_path, run.capabilities_path, run.edges_path)
        ):
            missing_ch3 = [
                p.as_posix()
                for p in (run.ledger_path, run.semantics_path, run.capabilities_path, run.edges_path)
                if not p.is_file()
            ]
            try:
                m._restore_file(run.root / m.STABLE_PATH, local.stable_snapshot)
                if run.source == "chapter5":
                    m._restore_file(run.root / m.CHAPTER5_STABLE_PATH, local.chapter5_stable_snapshot)
            except OSError:
                pass
            reason_msg = "b_route_pure_ch5_missing_legacy_ch3_topology_artifacts:" + ",".join(missing_ch3)
            m._mark_attempt_refresh_failure(
                run.root, attempt, "planning_topology_refresh_failed", reason_msg
            )
            return None, m._refresh_failure_summary(
                run.root,
                source=run.source,
                trigger_run_id=run.trigger_run_id,
                topology_revision=attempt.get("identity", {}).get("revision"),
                semantic_triplet_closure_passed=True,
                family="planning_topology_refresh_failed",
                reason=reason_msg,
                attempt_written=local.attempt_written,
            )
        else:
            try:
                m.copy_planning_artifacts(
                    run.root, data.source_manifest, run.ledger_path, run.semantics_path, run.capabilities_path, run.edges_path
                )
            except (OSError, ValueError) as exc:
                try:
                    m._restore_file(run.root / m.STABLE_PATH, local.stable_snapshot)
                    if run.source == "chapter5":
                        m._restore_file(run.root / m.CHAPTER5_STABLE_PATH, local.chapter5_stable_snapshot)
                except OSError:
                    pass
                m._mark_attempt_refresh_failure(
                    run.root, attempt, "planning_topology_refresh_failed", str(exc)
                )
                return None, m._refresh_failure_summary(
                    run.root,
                    source=run.source,
                    trigger_run_id=run.trigger_run_id,
                    topology_revision=attempt.get("identity", {}).get("revision"),
                    semantic_triplet_closure_passed=True,
                    family="planning_topology_refresh_failed",
                    reason=str(exc),
                    attempt_written=local.attempt_written,
                )
            planning_status = "written"
    return planning_status, None


def _refresh_result(m, run, data, review, attempt, local, closure_passed, planning_status):
    if closure_passed:
        publication_status, publication_reason = m.maybe_publish(run.root, run.publish_if_eligible)
    else:
        publication_status, publication_reason = "deferred", "closure_not_passed"
    summary = {
        "schema_version": "chapter-knowledge-refresh-summary.v1",
        "source": run.source,
        "trigger_run_id": run.trigger_run_id,
        "topology_revision": attempt.get("identity", {}).get("revision"),
        "semantic_triplet_closure_passed": review.semantic_triplet_closure_passed,
        "closure_evidence_status": "verified" if review.closure_evidence_passed else "blocked",
        "closure_evidence_reason": review.closure_evidence_reason,
        "task_coverage_status": data.coverage.get("status", "unknown"),
        "triplet_evidence_status": (
            "verified" if review.triplet_evidence_passed else "blocked"
        ),
        "triplet_evidence_reason": review.triplet_evidence_reason,
        "closure_passed": closure_passed,
        "chapter_closure_status": "passed" if closure_passed else "concern",
        "local_refresh_status": local.local_status,
        "local_refresh_failure_family": None,
        "planning_artifact_status": planning_status,
        "publication_status": publication_status,
        "publication_reason": publication_reason,
        "current_generation_id": m.current_generation(run.root),
        "attempt_path": m.ATTEMPT_PATH.as_posix() if run.refresh_local else None,
        "stable_path": m.STABLE_PATH.as_posix() if run.refresh_local and closure_passed else None,
        "stabilized_path": (
            m.CHAPTER5_STABLE_PATH.as_posix()
            if run.source == "chapter5" and run.refresh_local and closure_passed
            else None
        ),
    }
    return summary
