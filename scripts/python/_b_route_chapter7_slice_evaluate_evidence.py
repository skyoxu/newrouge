"""Report runtime evidence, wiring, tests, and final scene preservation."""

from __future__ import annotations

from types import SimpleNamespace


def _reuse_slice_runtime_evidence(m, root_path, selector, selection, result, raw_evidence, delivery_profile):
    _, norm_slice, _ = selector
    matched_flow_docs = selection.matched_flow_docs
    task_contexts = result.task_contexts
    reused_ui_obligations, rejected_evidence, failed_runtime_evidence = m._evaluate_evidence_reuse(
        root_path,
        raw_records=raw_evidence,
        task_contexts=task_contexts,
        target_flow_ids=set(matched_flow_docs.keys()),
        target_slice=norm_slice,
        expected_profile=delivery_profile,
    )
    _append_failed_runtime_evidence(m, root_path, selection, result, failed_runtime_evidence)
    reused_flows, reused_keys, reused_test_paths = _append_reused_runtime_evidence(m,
        root_path, selection, result, reused_ui_obligations,
    )
    return SimpleNamespace(
        reused_ui_obligations=reused_ui_obligations, rejected_evidence=rejected_evidence,
        reused_flows=reused_flows, reused_keys=reused_keys, reused_test_paths=reused_test_paths,
    )


def _append_failed_runtime_evidence(m, root_path, selection, result, failed_runtime_evidence):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    for idx_f, frev in enumerate(failed_runtime_evidence):
        return_stages.append("6")
        f_bref = frev.get("binding_ref") or primary_binding_ref
        f_tid = frev.get("task_id") if frev.get("task_id") is not None else primary_tid
        f_fid = frev.get("flow_id") or primary_flow_id
        f_diag = m._diag(
            m.codec.ReasonCode.CONFLICT,
            stage=m.codec.Stage.TARGET,
            entity_id=str(frev.get("test_path") or frev.get("evidence_path") or f"runtime-evidence-{idx_f + 1}"),
            expected="passed real-engine-input execution with tests > 0 and failures == errors == skipped == 0",
            actual={
                "reason": frev.get("reason"),
                "test_path": frev.get("test_path"),
                "evidence_path": frev.get("evidence_path"),
                "return_stage": "6",
            },
            resume_ref=frev.get("evidence_path") or frev.get("test_path") or f_bref,
        )
        all_diagnostics.append(f_diag)
        blocked_items.append(
            m._make_item(
                item_id=f"runtime-evidence-failed:{idx_f + 1}:{frev.get('test_path') or 'evidence'}",
                category="runtime_evidence_failed",
                status="failed",
                binding_ref=f_bref,
                task_id=f_tid,
                flow_id=f_fid,
                evidence_ref=m._declaring_evidence_ref(
                    root_path,
                    [frev.get("evidence_path"), frev.get("test_path"), f_bref, *default_declaring_candidates],
                    fallback_digest=frev.get("evidence_sha256"),
                ),
                summary=f"Runtime UI evidence failed/skipped/empty ({frev.get('reason')}): {frev.get('test_path') or frev.get('evidence_path')}",
                details=frev,
            )
        )



def _append_reused_runtime_evidence(m, root_path, selection, result, reused_ui_obligations):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    verified_items = result.verified_items
    reused_flows: set[str] = set()
    reused_keys: set[tuple[str | None, int, str]] = set()
    reused_test_paths: set[str] = set()
    for rev in reused_ui_obligations:
        if rev.get("flow_id"):
            reused_flows.add(str(rev["flow_id"]))
        reused_keys.add((rev.get("flow_id"), int(rev["task_id"]), str(rev["obligation_id"])))
        if rev.get("test_path"):
            reused_test_paths.add(str(rev["test_path"]).casefold())
        verified_items.append(
            m._make_item(
                item_id=f"reused:{rev['obligation_id']}:T{rev['task_id']}",
                category="real_engine_input",
                status="verified",
                binding_ref=rev["binding_ref"] or primary_binding_ref,
                task_id=rev["task_id"],
                flow_id=rev["flow_id"] or primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(
                    root_path,
                    [rev["evidence_path"], rev["test_path"], rev["binding_ref"], *default_declaring_candidates],
                    fallback_digest=rev.get("evidence_sha256"),
                ),
                summary=f"Reused verified Chapter 6 real-engine-input UI evidence for Task {rev['task_id']} ({rev['test_path']}).",
                details={
                    "test_path": rev["test_path"],
                    "test_sha256": rev["test_sha256"],
                    "input_set_digest": rev["input_set_digest"],
                    "tests": rev["tests"],
                    "reused_from_chapter6": True,
                },
            )
        )
    return reused_flows, reused_keys, reused_test_paths


def _inspect_slice_wiring(m, root_path, selection, result, semantic):
    scene_paths = semantic.scene_paths
    adapter_paths = semantic.adapter_paths
    all_impl_objects = semantic.all_impl_objects
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    wiring_report = m.inspect_scene_and_adapter_wiring(
        root_path,
        scene_paths=scene_paths,
        adapter_paths=adapter_paths,
        binding_objects=all_impl_objects,
    )
    for finding in wiring_report["findings"]:
        rstage = str(finding.get("return_stage") or "4")
        return_stages.append(rstage)
        ref_path = finding.get("adapter_path") or finding.get("scene_path") or primary_binding_ref
        diag = m._diag(
            m.codec.ReasonCode.CONFLICT,
            stage=m.codec.Stage.TARGET,
            entity_id=str(finding.get("node_path") or ref_path),
            expected="intact scene/adapter binding, compatible Godot node type, and valid lifecycle",
            actual={
                "failure_kind": finding["failure_kind"],
                "scene_path": finding.get("scene_path"),
                "adapter_path": finding.get("adapter_path"),
                "node_path": finding.get("node_path"),
                "return_stage": rstage,
            },
            resume_ref=ref_path,
        )
        all_diagnostics.append(diag)
        blocked_items.append(
            m._make_item(
                item_id=f"wiring:{finding['failure_kind']}:{finding.get('node_path') or ref_path}",
                category="wiring_check",
                status="failed",
                binding_ref=primary_binding_ref,
                task_id=primary_tid,
                flow_id=primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, [ref_path, *default_declaring_candidates]),
                summary=finding["message"],
                details=finding,
            )
        )
    return wiring_report


def _inspect_bound_slice_tests(m, root_path, selection, result, semantic, runtime, manifest_docs):
    for mrel, mdoc in sorted(manifest_docs.items()):
        target_ids = _target_runtime_test_ids(m, selection, semantic, mdoc)
        for test_row in mdoc.get("tests") or []:
            _inspect_bound_slice_test(m, root_path, selection, result, runtime.reused_test_paths, mrel, test_row, target_ids)


def _target_runtime_test_ids(m, selection, semantic, mdoc):
    matched_flow_docs = selection.matched_flow_docs
    target_tids = selection.target_tids
    target_stage5_test_ids = semantic.target_stage5_test_ids
    target_manifest_test_ids: set[str] = set(target_stage5_test_ids)
    for mflow in mdoc.get("flows") or []:
        if not isinstance(mflow, dict):
            continue
        mfid = str(mflow.get("id") or "")
        mf_tids = {int(x) for x in (mflow.get("task_ids") or []) if type(x) is int}
        if mfid in matched_flow_docs or (mf_tids & target_tids):
            for tid_s in mflow.get("test_ids") or []:
                if str(tid_s).strip():
                    target_manifest_test_ids.add(str(tid_s).strip())
            for hoff in mflow.get("handoffs") or []:
                if isinstance(hoff, dict):
                    for tid_s in hoff.get("test_ids") or []:
                        if str(tid_s).strip():
                            target_manifest_test_ids.add(str(tid_s).strip())
    return target_manifest_test_ids


def _inspect_bound_slice_test(
    m,
    root_path, selection, result, reused_test_paths, mrel, test_row, target_manifest_test_ids,
):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    pending_items = result.pending_items
    if not isinstance(test_row, dict):
        return
    tid_label = str(test_row.get("id") or "").strip()
    if target_manifest_test_ids and tid_label and tid_label not in target_manifest_test_ids:
        return
    tpath = m._norm_rel(str(test_row.get("path") or ""))
    tstate = str(test_row.get("state") or "").strip().lower()
    tid_key = tid_label or tpath
    if tstate == "planned":
        pending_items.append(
            m._make_item(
                item_id=f"planned-test:{tid_key}",
                category="planned_test_obligation",
                status="pending",
                binding_ref=primary_binding_ref,
                task_id=primary_tid,
                flow_id=primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, [mrel, *default_declaring_candidates]),
                summary=f"Planned test '{tid_key}' ({tpath}) is not executed yet (never counted as passed).",
                details={"test_path": tpath, "manifest_path": mrel, "state": "planned"},
            )
        )
        return
    if tpath:
        _report_bound_test_integrity(m, root_path, selection, result, reused_test_paths, mrel, tpath, tid_key, tstate)


def _report_bound_test_integrity(m, root_path, selection, result, reused_test_paths, mrel, tpath, tid_key, tstate):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    pending_items = result.pending_items
    integrity = m._inspect_test_file_integrity(root_path, tpath)
    if integrity["status"] in {"empty", "skipped", "missing", "unsafe"}:
        return_stages.append("5" if integrity["status"] in {"missing", "unsafe"} else "6")
        diag = m._diag(
            m.codec.ReasonCode.UNSAFE_PATH if integrity["status"] == "unsafe" else m.codec.ReasonCode.CONFLICT,
            stage=m.codec.Stage.PATH if integrity["status"] == "unsafe" else m.codec.Stage.TARGET,
            entity_id=tid_key,
            expected="executable non-empty non-skipped repository-contained bound test file",
            actual={"test_path": tpath, "integrity": integrity["status"], "reason": integrity["reason"]},
            resume_ref=tpath,
        )
        all_diagnostics.append(diag)
        blocked_items.append(
            m._make_item(
                item_id=f"test-integrity:{tid_key}",
                category="test_evidence_integrity",
                status="failed",
                binding_ref=primary_binding_ref,
                task_id=primary_tid,
                flow_id=primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, [tpath, mrel, *default_declaring_candidates]),
                summary=f"Bound test '{tid_key}' failed integrity check: {integrity['reason']} ({tpath}).",
                details=integrity,
            )
        )
    elif integrity["path"].casefold() not in reused_test_paths:
        # P-05: Unexecuted implemented bound test stays in pending_items (never silently treated as runtime passed!).
        pending_items.append(
            m._make_item(
                item_id=f"unexecuted-test:{tid_key}",
                category="unexecuted_bound_test",
                status="pending",
                binding_ref=primary_binding_ref,
                task_id=primary_tid,
                flow_id=primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, [integrity["path"], mrel, *default_declaring_candidates]),
                summary=f"Implemented bound test '{tid_key}' ({integrity['path']}) has no matching runtime execution evidence yet.",
                details={"test_path": integrity["path"], "manifest_path": mrel, "state": tstate or "implemented"},
            )
        )


def _verify_final_manual_regions(m, root_path, selection, inputs, result, tamper, wiring_report):
    gap_doc = inputs.gap_doc
    early_manual_preserved = tamper.manual_preserved
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    manual_regions_preserved = early_manual_preserved
    if isinstance(gap_doc, dict) and early_manual_preserved:
        manual_regions_preserved, manual_violations = m._check_manual_region_preservation(
            root_path, wiring_report=wiring_report, gap_doc=gap_doc
        )
        for mv in manual_violations:
            return_stages.append("4")
            all_diagnostics.append(mv["diagnostic"])
            blocked_items.append(
                m._make_item(
                    item_id=f"manual-region:{mv.get('scene_path') or 'scene'}",
                    category="native_scene_manual_region",
                    status="blocked",
                    binding_ref=primary_binding_ref,
                    task_id=primary_tid,
                    flow_id=primary_flow_id,
                    evidence_ref=m._declaring_evidence_ref(root_path, [mv.get("scene_path"), *default_declaring_candidates]),
                    summary=f"Proposed scene patch violates native .tscn manual regions: {mv['reason']}",
                    details=mv,
                )
            )
    return manual_regions_preserved
