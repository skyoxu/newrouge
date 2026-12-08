"""Load, verify, and bind live refresh inputs."""

from __future__ import annotations

from types import SimpleNamespace


def _load_refresh_inputs(m, run, b_ch5, b_route_pure_ch5):
    reconciliation = m.load_json(run.reconciliation_path, {}) if run.source == "chapter5" else {}
    readiness = m.load_json(run.readiness_path, {}) if run.source == "chapter5" else {}
    if b_route_pure_ch5 and b_ch5 is not None:
        synth = b_ch5.synthesize_b_route_refresh_inputs(
            run.root, reconciliation=reconciliation, readiness=readiness
        )
        source_manifest = m.load_json(run.source_manifest_path, synth["source_manifest"])
        ledger = m.load_json(run.ledger_path, synth["ledger"])
        semantics = m.load_json(run.semantics_path, synth["semantics"])
        capabilities = m.load_json(run.capabilities_path, synth["capabilities"])
        edges = m.load_json(run.edges_path, synth["edges"])
        candidates = m.load_json(run.candidates_path, synth["candidates"])
    else:
        source_manifest = m.load_json(run.source_manifest_path, {})
        ledger = m.load_json(run.ledger_path, {})
        semantics = m.load_json(run.semantics_path, {})
        capabilities = m.load_json(run.capabilities_path, {})
        edges = m.load_json(run.edges_path, {})
        candidates = m.load_json(run.candidates_path, {})
    coverage = m.load_json(run.coverage_path, {}) if run.source == "chapter3" else {}
    persisted_report = m.load_json(run.report_path, {}) if run.source == "chapter3" else {}
    return SimpleNamespace(
        source_manifest=source_manifest,
        ledger=ledger,
        semantics=semantics,
        capabilities=capabilities,
        edges=edges,
        candidates=candidates,
        coverage=coverage,
        persisted_report=persisted_report,
        reconciliation=reconciliation,
        readiness=readiness,
    )


def _review_refresh_inputs(m, run, data):
    triplet_attestation = (
        m.load_json(run.triplet_attestation_path, {})
        if run.source == "chapter3" and run.triplet_status == "passed"
        else {}
    )
    triplet_evidence_passed, triplet_evidence_reason = (
        m.verify_triplet_attestation(run.root, triplet_attestation)
        if run.source == "chapter3" and run.triplet_status == "passed"
        else (False, f"triplet_status_{run.triplet_status}")
    )
    if run.source == "chapter3":
        report, closure_evidence_passed, closure_evidence_reason = m.closure_evidence(
            run.root, run.source, data.source_manifest, data.ledger, data.semantics, data.candidates, data.coverage, data.persisted_report
        )
        semantic_triplet_closure_passed = (
            closure_evidence_passed
            and run.triplet_status == "passed"
            and triplet_evidence_passed
        )
        task_details_override = None
        effective_edges = data.edges
    else:
        report, closure_evidence_passed, closure_evidence_reason = m.chapter5_closure_evidence(
            run.root,
            data.source_manifest,
            data.ledger,
            data.reconciliation,
            data.readiness,
            source_manifest_path=run.source_manifest_path,
            ledger_path=run.ledger_path,
            semantics_path=run.semantics_path,
        )
        triplet_evidence_passed = True
        triplet_evidence_reason = "not_applicable_chapter5"
        semantic_triplet_closure_passed = closure_evidence_passed
        task_details_override = m.task_details_from_task_views(run.root, data.candidates)
        effective_edges = dict(data.edges)
        merged_edges = list(data.edges.get("edges", [])) if isinstance(data.edges, dict) else []
        merged_edges.extend(
            row for row in data.reconciliation.get("topology_edges", [])
            if isinstance(row, dict)
        )
        effective_edges["edges"] = merged_edges
    return SimpleNamespace(
        report=report,
        closure_evidence_passed=closure_evidence_passed,
        closure_evidence_reason=closure_evidence_reason,
        semantic_triplet_closure_passed=semantic_triplet_closure_passed,
        task_details_override=task_details_override,
        effective_edges=effective_edges,
        triplet_evidence_passed=triplet_evidence_passed,
        triplet_evidence_reason=triplet_evidence_reason,
    )


def _build_attempt(m, run, data, review):
    attempt = m.build_workspace_view(
        run.source, run.trigger_run_id, data.source_manifest, data.ledger, data.semantics, data.capabilities,
        review.effective_edges, data.candidates, review.report, run.triplet_status, "last_attempt",
        closure_passed_override=review.semantic_triplet_closure_passed,
        task_details_override=review.task_details_override,
        reconciliation=data.reconciliation if run.source == "chapter5" else None,
        readiness=data.readiness if run.source == "chapter5" else None,
    )
    attempt.setdefault("chapter_run", {})["closure_evidence_status"] = (
        "verified" if review.closure_evidence_passed else "blocked"
    )
    attempt["chapter_run"]["closure_evidence_reason"] = review.closure_evidence_reason
    attempt["chapter_run"]["task_coverage_status"] = data.coverage.get("status", "unknown")
    attempt["chapter_run"]["triplet_evidence_status"] = (
        "verified" if review.triplet_evidence_passed else "blocked"
    )
    attempt["chapter_run"]["triplet_evidence_reason"] = review.triplet_evidence_reason
    if run.triplet_status == "passed" and not review.triplet_evidence_passed:
        attempt.setdefault("problems", []).append({
            "kind": "triplet_baseline_evidence_invalid",
            "reason": review.triplet_evidence_reason,
        })
        attempt["status"] = "concern"
        attempt["fresh"] = False
        attempt["chapter_run"]["closure_passed"] = False
    return attempt



def _bind_stable_input_hash(m, run, data, attempt):
    stable_input_hash = None
    if run.source == "chapter5":
        input_fingerprint = data.reconciliation.get("input_fingerprint")
        if isinstance(input_fingerprint, dict):
            stable_input_hash = str(input_fingerprint.get("sha256") or "")
        elif isinstance(input_fingerprint, str) and input_fingerprint.strip():
            stable_input_hash = "sha256:" + m._canonical_payload_sha({
                "route": "B",
                "input_fingerprint": input_fingerprint.strip(),
                "applicable_set_digest": data.readiness.get("applicable_set_digest"),
                "reconciliation_sha256": data.readiness.get("reconciliation_sha256"),
                "readiness": data.readiness.get("readiness"),
                "closure_allowed": data.readiness.get("closure_allowed"),
            })
        else:
            stable_input_hash = ""
        if not stable_input_hash:
            stable_input_hash = "sha256:" + m._canonical_payload_sha({
                "source_revision": data.reconciliation.get("source_revision"),
                "extraction_b_snapshot_id": data.reconciliation.get("extraction_b_snapshot_id"),
                "chapter3_topology_sha256": data.reconciliation.get("chapter3_topology_sha256"),
                "readiness": data.readiness.get("readiness"),
                "closure_allowed": data.readiness.get("closure_allowed"),
            })
        attempt.setdefault("chapter_run", {})["stable_input_hash"] = stable_input_hash
    return stable_input_hash



def _verify_live_b_refresh(run, data, review, attempt, b_ch5, b_route_pure_ch5):
    if (
        run.source == "chapter5"
        and review.semantic_triplet_closure_passed
        and (b_route_pure_ch5 or isinstance(data.readiness.get("input_fingerprint"), str))
    ):
        if b_ch5 is None:
            review.semantic_triplet_closure_passed = False
            review.closure_evidence_passed = False
            review.closure_evidence_reason = "b_route_readiness_module_unavailable"
        else:
            re_report, re_ok, re_reason = b_ch5.verify_b_route_closure_evidence(
                run.root,
                reconciliation=data.reconciliation,
                readiness=data.readiness,
            )
            if not re_ok:
                review.report = re_report
                review.semantic_triplet_closure_passed = False
                review.closure_evidence_passed = False
                review.closure_evidence_reason = re_reason
                attempt["status"] = "concern"
                attempt["fresh"] = False
                attempt.setdefault("chapter_run", {})["closure_passed"] = False
                attempt["chapter_run"]["closure_evidence_status"] = "blocked"
                attempt["chapter_run"]["closure_evidence_reason"] = re_reason
