"""Verify scoped runtime tasks and persist the checked batch evidence."""

from __future__ import annotations


def _verify_under_lease(
    m, root, godot_bin, timeout, task_id, global_timeout, mode, pre_gate_res, scan_revision, tasks, selected_ids,
):
    before_pointers = m._b_route_parity._snapshot_publication_pointers(root) if mode == 'workspace' else None
    lease_cm = (
        m._b_route_parity.acquire_runtime_scope_leases(root, pre_gate_res, consumer="project_health_runtime")
        if pre_gate_res and not pre_gate_res.get("legacy_a_passthrough") and pre_gate_res.get("gated_task_ids")
        else m.nullcontext({"lease_acquired": False, "scope_ids": [], "uses_global_writer_lock": False})
    )
    try:
        with lease_cm:

            results, manifest, batch = _execute_snapshot(m, root, godot_bin, timeout, global_timeout, mode, scan_revision, tasks)
            return _record_batch(m, root, results, manifest, batch, mode, scan_revision, selected_ids, task_id, before_pointers)
    except m._ch6_gate.Chapter6GateBlockedError as exc:
        raise m.RuntimeGateBlockedError(exc.gate_result) from exc



def _execute_snapshot(m, root, godot_bin, timeout, global_timeout, mode, scan_revision, tasks):
    deadline = m.time.monotonic() + global_timeout
    results = []
    inputs_match, input_reason = (True, None) if mode == 'workspace' else m._runtime_inputs_match(root, scan_revision)
    manifest = None
    if not inputs_match:
        results = [m._unverified_evidence(root, task, scan_revision, input_reason) for task in tasks]
    else:
        batch = m.base_dir(root) / 'runtime/batches' / m.uuid.uuid4().hex
        manifest = m.prepare_snapshot(root, batch / 'source', scan_revision, mode, deadline)
        for task in tasks:
            task['_execution_root'] = str(batch / 'source')
        for task in tasks:
            remaining = int(deadline - m.time.monotonic())
            if remaining <= m.CLEANUP_MARGIN_SECONDS:
                break
            inner_timeout = min(timeout, remaining - m.CLEANUP_MARGIN_SECONDS)
            results.append(m._run_task(root, task, godot_bin, inner_timeout, manifest['source_revision']))
        for task in tasks[len(results):]:
            results.append(m._unverified_evidence(root, task, scan_revision,
                           "Global runtime verification timeout reached before this task started"))
    return results, manifest, batch if manifest is not None else None



def _record_batch(m, root, results, manifest, batch, mode, scan_revision, selected_ids, task_id, before_pointers):
    stable = m._scan_revision(root) == scan_revision and m._main_revision(root) == scan_revision
    inputs_unchanged = manifest is not None and all((batch / 'source' / path).is_file() and
        m.hashlib.sha256((batch / 'source' / path).read_bytes()).hexdigest() == digest
        for path, digest in manifest['files'].items())
    for result in results:
        result['verification_mode'] = mode
        result['task_definition_revision'] = scan_revision
        result['input_snapshot'] = (batch / 'input-manifest.json').relative_to(root).as_posix() if manifest else None
        result['workspace_verified'] = mode == 'workspace' and result['status'] == 'passed' and inputs_unchanged
        result["runtime_verified"] = (result["status"] == "passed" and m._complete(result)
                                      and result["source_revision"] == scan_revision and stable and mode == 'main' and inputs_unchanged)
        if result["status"] == "passed" and (not inputs_unchanged or (mode == 'main' and not stable)):
            result["status"] = "runtime_unverified"
            result["reason"] = "Snapshot inputs, scan or local-main revision changed during runtime verification"
        m._persist_result(root, result)
    timed_out = any((result.get("reason") or "").startswith("Global runtime verification timeout")
                    for result in results)
    output = m.base_dir(root) / "runtime" / ('latest.json' if mode == 'main' else 'workspace-latest.json')
    merge_ids = selected_ids if selected_ids is not None else ({task_id} if task_id is not None else None)
    if mode == 'main' and merge_ids is not None and output.exists():
        previous = m.read_json(output)
        if previous.get("source_revision") == scan_revision:
            results = [row for row in previous.get("tasks", [])
                       if str(row.get("task_id")) not in merge_ids] + results
    m.write_json(output, {"schema_version": "newrouge.project-health-runtime-index.v1",
                        "source_revision": scan_revision if mode == 'main' else manifest['source_revision'],
                        "verification_mode": mode, "tasks": results,
                        "summary": m._summary(results, timed_out)})
    if before_pointers is not None:
        pointers_ok, mutated_pointers, _ = m._b_route_parity._diff_publication_pointers(root, before_pointers)
        if not pointers_ok:
            raise m.RuntimeGateBlockedError(
                {
                    "ok": False,
                    "route": "blocked",
                    "reason_code": "conflict",
                    "public_reason_code": "conflict",
                    "reason": f"workspace_mode_mutated_publication_pointers:{','.join(mutated_pointers)}",
                    "blocked_by": "b_route_chapter6_gate",
                    "return_stage": "5",
                    "mutated_publication_pointers": mutated_pointers,
                    "runtime_verified": False,
                    "default_b_enabled": False,
                }
            )
    return m.read_json(output)
