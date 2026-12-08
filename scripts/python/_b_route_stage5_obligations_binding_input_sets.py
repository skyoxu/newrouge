"""Stage5 obligations binding input sets."""

from __future__ import annotations


def _verify_candidate_input_sets(
    _owner, binding_path, conserved_task_ids, pre_sync_overrides, read_operation_id, root,
    stage5_binding_raw, virtual_files,
):
    candidate_overlay: dict[str, bytes] = {binding_path: stage5_binding_raw, **virtual_files}
    task_input_set_digests: dict[str, str] = {}
    with _owner.commit.read_operation_context(read_operation_id, pre_sync_bytes=pre_sync_overrides):
        for tid in conserved_task_ids:
            iset = _owner.input_set.resolve_input_set(
                root,
                tid,
                candidate_binding=binding_path,
                candidate_overlay=candidate_overlay,
                max_attempts=1,
            )
            if not iset["ok"] or not iset["stable"] or not iset["valid_input_set"] or iset["route"] != "B":
                first_diag = iset["diagnostics"][0] if iset["diagnostics"] else None
                if first_diag is not None:
                    _owner._fail(
                        _owner.codec.ReasonCode(first_diag["reason_code"]),
                        first_diag["expected"],
                        first_diag["actual"],
                        entity_id=first_diag.get("entity_id") or str(tid),
                        resume_ref=first_diag.get("resume_ref"),
                        stage=_owner.codec.Stage(first_diag["stage"]) if first_diag.get("stage") else _owner.codec.Stage.BUNDLE,
                        return_stage=iset.get("return_stage") or "5",
                    )
                _owner._fail(
                    _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                    "Story 3.5 resolve_input_set passing with candidate Stage-5 binding",
                    {"task_id": tid, "route": iset.get("route")},
                    entity_id=str(tid),
                    return_stage=iset.get("return_stage") or "5",
                )
            _owner._require(
                iset["uses_candidate_binding"] is True and iset["input_set_digest"] is not None,
                "Story 3.5 candidate single-slot replacement active",
                {"task_id": tid, "uses_candidate_binding": iset["uses_candidate_binding"]},
                _owner.codec.ReasonCode.CONFLICT,
                entity_id=str(tid),
                return_stage="5",
            )
            task_input_set_digests[str(tid)] = iset["input_set_digest"]
    return task_input_set_digests
