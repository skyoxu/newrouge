"""Chapter6 gate execution boundary."""

from __future__ import annotations


def _verify_execution_boundary_scope(_owner, self, res, started, step_name):
    if not self.legacy_a_passthrough:
        live_scopes = tuple(res.get("scope_ids") or ())
        if self.inherited_lease:
            if not set(live_scopes).issubset(set(self.scope_ids)):
                d = _owner._diag(
                    _owner.codec.ReasonCode.INPUT_STALE,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=str(self.task_id),
                    expected=list(self.scope_ids),
                    actual={"scope_ids": list(live_scopes), "return_stage": "5"},
                )
                blocked = _owner._blocked_result(
                    task_id=self.task_id,
                    operation=self.operation,
                    consumer=self.consumer,
                    lock_mode="scope",
                    route=str(res.get("route") or "B"),
                    reason_code=_owner.codec.ReasonCode.INPUT_STALE.value,
                    reason="scope_ids_expanded_beyond_parent_lease",
                    return_stage="5",
                    diagnostics=[d],
                    started=started,
                )
                _owner.record_chapter6_gate_event(
                    self.root,
                    task_id=self.task_id,
                    consumer=self.consumer,
                    event_kind="boundary_drift_stopped",
                    gate_result=blocked,
                    out_dir=self.out_dir,
                    extra={"step_name": step_name},
                )
                raise _owner.Chapter6GateBlockedError(blocked)
        elif live_scopes != self.scope_ids:
            d = _owner._diag(
                _owner.codec.ReasonCode.INPUT_STALE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(self.task_id),
                expected=list(self.scope_ids),
                actual={"scope_ids": list(live_scopes), "return_stage": "5"},
            )
            blocked = _owner._blocked_result(
                task_id=self.task_id,
                operation=self.operation,
                consumer=self.consumer,
                lock_mode="scope",
                route=str(res.get("route") or "B"),
                reason_code=_owner.codec.ReasonCode.INPUT_STALE.value,
                reason="scope_ids_drifted",
                return_stage="5",
                diagnostics=[d],
                started=started,
            )
            _owner.record_chapter6_gate_event(
                self.root,
                task_id=self.task_id,
                consumer=self.consumer,
                event_kind="boundary_drift_stopped",
                gate_result=blocked,
                out_dir=self.out_dir,
                extra={"step_name": step_name},
            )
            raise _owner.Chapter6GateBlockedError(blocked)
