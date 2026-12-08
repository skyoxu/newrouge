"""Input set resolved input summary."""

from __future__ import annotations


def _finish_valid_input_set(
    _owner,
    root_path,
    observations,
    result,
    task_id,
    route,
    master_tasks,
    master_row,
    back_by_tid,
    gameplay_by_tid,
    transitive_deps,
    extra_adr_refs,
    extra_overlay_refs,
    extra_contract_refs,
    items,
    entity_id,
    scope_ids_set,
    sealed_log_paths,
):
    task_rows_for_refs = [
        master_row,
        *back_by_tid.get(task_id, []),
        *gameplay_by_tid.get(task_id, []),
    ]
    for dep_tid in transitive_deps:
        task_rows_for_refs.append(master_tasks[dep_tid])
        task_rows_for_refs.extend(back_by_tid.get(dep_tid, []))
        task_rows_for_refs.extend(gameplay_by_tid.get(dep_tid, []))
    _owner._collect_task_adrs_overlays_contracts(
        root=root_path,
        observations=observations,
        task_rows=task_rows_for_refs,
        extra_adr_refs=extra_adr_refs,
        extra_overlay_refs=extra_overlay_refs,
        extra_contract_refs=extra_contract_refs,
        items=items,
        entity_id=entity_id,
    )

    # 7. Record codec & environment/rules items.
    _owner._collect_environment_items(items)

    # Finalize sorted items and compute canonical input_set_digest.
    sorted_items = [items[key] for key in sorted(items)]
    digest = _owner.compute_input_set_digest(
        task_id=task_id,
        route=route,
        uses_candidate_binding=result["uses_candidate_binding"],
        items=sorted_items,
    )
    result["items"] = sorted_items
    result["input_set_digest"] = digest
    result["valid_input_set"] = True
    result["scope_ids"] = sorted(s for s in scope_ids_set if s != _owner.op_scope.WRITER_SCOPE)
    result["clean_clone_sealed_logs"] = sorted(sealed_log_paths)


def _compare_resolved_input_baseline(_owner, observations, result, task_id, baseline_arg):
    if baseline_arg is not None:
        if type(baseline_arg) is dict:
            baseline_doc = _owner._validate_baseline_doc(
                baseline_arg, expected_task_id=task_id, resume_ref=None
            )
        else:
            b_rel = _owner.preflight.path(str(baseline_arg))
            b_raw = observations.read(b_rel)
            baseline_doc = _owner._validate_baseline_doc(
                _owner.codec.strict_json_loads(b_raw),
                expected_task_id=task_id,
                resume_ref=b_rel,
            )
        cmp_res = _owner.compare_input_sets(baseline_doc, result)
        result["freshness"] = {
            "compared": True,
            "fresh": cmp_res["fresh"],
            "status": cmp_res["status"],
            "baseline_digest": cmp_res["baseline_digest"],
            "current_digest": cmp_res["current_digest"],
            "return_stage": cmp_res["return_stage"],
            "invalidated_items": cmp_res["invalidated_items"],
        }
        result["return_stage"] = cmp_res["return_stage"]
        if cmp_res["fresh"]:
            result["ok"] = True
        else:
            result["ok"] = False
            result["diagnostics"].extend(cmp_res["diagnostics"])
    else:
        result["ok"] = True


def _finish_input_resolution_with_reread(
    _owner,
    before_reread,
    observations,
    initial_graph_bytes,
    entity_id,
    result,
    task_id,
    operation,
    lock_mode,
):
    if before_reread is not None:
        before_reread()
    drift = observations.finish()
    if initial_graph_bytes is not None:
        try:
            bypass_token = _owner.commit._PASS_CACHE.set(None)
            try:
                final_graph = _owner.journal.operation_state_graph(observations.root)
            finally:
                _owner.commit._PASS_CACHE.reset(bypass_token)
            if final_graph["local_bytes"] != initial_graph_bytes:
                drift.append(
                    _owner._diag(
                        _owner.codec.ReasonCode.FILE_CHANGED,
                        stage=_owner.codec.Stage.BUNDLE,
                        entity_id=entity_id,
                        expected="unchanged operation_state_graph during read-only InputSet resolution",
                        actual="operation store changed during InputSet resolution",
                        resume_ref=_owner.resolver.OP_STORE,
                    )
                )
        except _owner.codec.CodecError as error:
            drift.append(error.diagnostic.to_dict())
        except (OSError, ValueError, RuntimeError) as error:
            drift.append(
                _owner._diag(
                    _owner.codec.ReasonCode.FILE_CHANGED,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=entity_id,
                    expected="stable operation_state_graph during InputSet resolution",
                    actual=type(error).__name__,
                    resume_ref=_owner.resolver.OP_STORE,
                )
            )

    if drift:
        old_diags = list(result["diagnostics"])
        result = _owner._base_result(task_id, operation, lock_mode=lock_mode)
        result["diagnostics"] = [*old_diags, *drift]
        result["stable"] = False
        result["ok"] = False
        return result, True

    result["stable"] = True
    return result, False


def _record_input_codec_failure(_owner, error, result, entity_id):
    diag_dict = error.diagnostic.to_dict()
    if diag_dict.get("entity_id") is None:
        diag_dict["entity_id"] = entity_id
    result["ok"] = False
    result["valid_input_set"] = False
    result["input_set_digest"] = None
    result["diagnostics"].append(diag_dict)
    result["return_stage"] = _owner._stage_for_diag(diag_dict)
    if diag_dict.get("reason_code") == _owner.codec.ReasonCode.DIGEST_CYCLE.value:
        result["return_stage"] = "3C"
    elif diag_dict.get("reason_code") == _owner.codec.ReasonCode.UNKNOWN_ENTITY.value:
        result["return_stage"] = "3C"
    if diag_dict.get("reason_code") == _owner.codec.ReasonCode.FILE_CHANGED.value:
        result["stable"] = False
        return result, True
    return None


def _record_input_read_failure(_owner, error, result, entity_id):
    result["ok"] = False
    result["valid_input_set"] = False
    result["input_set_digest"] = None
    result["diagnostics"].append(
        _owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="complete readable InputSet inputs",
            actual=f"{type(error).__name__}: {error}",
        )
    )
