"""Task resolver task origin reread."""

from __future__ import annotations


def _reread_task_origin_legacy_pending(_owner, state, drift):
    initial_legacy_top = state.graph_bytes_holder.get("legacy_top")
    initial_legacy_journals = state.graph_bytes_holder.get("legacy_journals")
    if initial_legacy_top is not None:
        try:
            final_legacy_top, final_legacy_journals = _owner._snapshot_legacy_journal_tree(state.observations.root, None)
            if final_legacy_top != initial_legacy_top or final_legacy_journals != initial_legacy_journals:
                drift.append(
                    _owner._diag(
                        _owner.codec.ReasonCode.FILE_CHANGED,
                        stage=_owner.codec.Stage.BUNDLE,
                        entity_id=str(state.validated_tid) if state.validated_tid is not None else None,
                        expected="unchanged legacy planning top-level entries and apply-journal presence during read-only resolution",
                        actual="legacy planning directory or apply-journal changed during resolution",
                        resume_ref="logs/ci/capability-planning",
                    )
                )
        except _owner.codec.CodecError as error:
            drift.append(error.diagnostic.to_dict())
        except (OSError, ValueError, RuntimeError) as error:
            drift.append(
                _owner._diag(
                    _owner.codec.ReasonCode.FILE_CHANGED,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=str(state.validated_tid) if state.validated_tid is not None else None,
                    expected="stable legacy planning directory during resolution",
                    actual=type(error).__name__,
                    resume_ref="logs/ci/capability-planning",
                )
            )


def _reread_task_origin_operation_store(_owner, state, drift):
    initial_graph_bytes = state.graph_bytes_holder["bytes"]
    if initial_graph_bytes is not None:
        try:
            final_graph = _owner.journal.operation_state_graph(state.observations.root)
            if final_graph["local_bytes"] != initial_graph_bytes:
                drift.append(
                    _owner._diag(
                        _owner.codec.ReasonCode.FILE_CHANGED,
                        stage=_owner.codec.Stage.BUNDLE,
                        entity_id=str(state.validated_tid) if state.validated_tid is not None else None,
                        expected="unchanged operation_state_graph during read-only resolution",
                        actual="operation store changed during resolution",
                        resume_ref=_owner.OP_STORE,
                    )
                )
        except _owner.codec.CodecError as error:
            drift.append(error.diagnostic.to_dict())
        except (OSError, ValueError, RuntimeError) as error:
            drift.append(
                _owner._diag(
                    _owner.codec.ReasonCode.FILE_CHANGED,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=str(state.validated_tid) if state.validated_tid is not None else None,
                    expected="stable operation_state_graph during resolution",
                    actual=type(error).__name__,
                    resume_ref=_owner.OP_STORE,
                )
            )


def _reread_task_origin_observations(_owner, state):
    if state.observations is not None:
        drift = state.observations.finish()
        _reread_task_origin_legacy_pending(_owner, state, drift)
        _reread_task_origin_operation_store(_owner, state, drift)
        if drift:
            old_diags = list(state.result["diagnostics"])
            state.result = _owner._base_result(state.validated_tid, state.validated_op)
            state.result["diagnostics"] = [*old_diags, *drift]
            state.result["stable"] = False
            state.result["ok"] = False
            state.result["route"] = "blocked"
            state.result["applicable_set_digest"] = None
        else:
            has_file_changed = any(
                row.get("reason_code") == _owner.codec.ReasonCode.FILE_CHANGED.value
                for row in state.result["diagnostics"]
            )
            if has_file_changed:
                old_diags = list(state.result["diagnostics"])
                state.result = _owner._base_result(state.validated_tid, state.validated_op)
                state.result["diagnostics"] = old_diags
                state.result["stable"] = False
                state.result["ok"] = False
                state.result["route"] = "blocked"
                state.result["applicable_set_digest"] = None
            else:
                state.result["stable"] = True
