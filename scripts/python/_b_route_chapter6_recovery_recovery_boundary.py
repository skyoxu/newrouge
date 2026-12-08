"""Chapter6 recovery recovery boundary."""

from __future__ import annotations

from typing import Any


def _verify_recovery_boundary_input_set(_owner, self, res):
    if self.input_set_digest and res.get("input_set_digest") != self.input_set_digest:
        diags: list[dict[str, Any]] = []
        rstage = "5"
        if isinstance(self.input_set_snapshot, dict):
            live_iset = _owner.input_set.resolve_input_set(self.root, self.task_id, operation=self.operation)
            cmp_res = _owner.input_set.compare_input_sets(self.input_set_snapshot, live_iset)
            diags = list(cmp_res.get("diagnostics") or [])
            if cmp_res.get("return_stage") in _owner.ch6_gate.STAGE_RANK:
                rstage = str(cmp_res["return_stage"])
        if not diags:
            diags = [
                _owner._diag(
                    _owner.codec.ReasonCode.INPUT_STALE,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=str(self.task_id),
                    expected=self.input_set_digest,
                    actual={"input_set_digest": res.get("input_set_digest"), "return_stage": rstage},
                    resume_ref=_owner._repo_rel(self.root, self.frozen_baseline_path) if self.frozen_baseline_path else None,
                )
            ]
        blocked = _owner._blocked_recovery_result(
            task_id=self.task_id,
            operation=self.operation,
            consumer=self.consumer,
            recommendation_only=False,
            route=str(res.get("route") or "B"),
            reason_code=str(diags[0].get("reason_code") or _owner.codec.ReasonCode.INPUT_STALE.value),
            reason="mid_recovery_input_set_drift",
            return_stage=rstage,
            resume_ref=_owner._extract_resume_ref(diags) or (_owner._repo_rel(self.root, self.frozen_baseline_path) if self.frozen_baseline_path else None),
            diagnostics=diags,
            started=_owner.time.monotonic(),
        )
        raise _owner.Chapter6RecoveryBlockedError(blocked)
