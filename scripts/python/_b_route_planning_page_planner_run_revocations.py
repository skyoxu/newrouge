"""Planning page planner run revocations."""

from __future__ import annotations


def _classify_revoked_planner_run(
    _owner, root, family, run_id, rel, state, selected, generated, registry_value,
    registry_problem, archived_tids, reopen_markers,
):
    tids: set[str] = set()
    _owner._transaction_ids(selected, tids)
    _owner._transaction_ids(generated, tids)
    recovery = state.get("recovery") if isinstance(state.get("recovery"), dict) else {}
    reasons: list[str] = []
    diagnostic = None
    if registry_value is None:
        if family == "mvg-planning" and recovery:
            reasons.append("registry_unverifiable")
            diagnostic = registry_problem
    else:
        epoch = registry_value.get("epoch")
        if type(recovery.get("epoch")) is int and recovery["epoch"] != epoch:
            reasons.append("epoch_invalidated")
            diagnostic = _owner._diag(_owner.codec.ReasonCode.INPUT_STALE, _owner.codec.Stage.TARGET, run_id,
                               {"epoch": epoch}, {"epoch": recovery["epoch"], "reasons": ["epoch_invalidated"]}, rel)
        revoked = tids & {str(v) for v in registry_value.get("revoked", []) if type(v) is str}
        if revoked:
            reasons.append("transaction_revoked")
            diagnostic = _owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, run_id,
                               "no revoked committed transaction", sorted(revoked)[:20], rel)
    if archived_tids and (tids & archived_tids):
        reasons.append("transaction_archived_by_clear")
        if diagnostic is None:
            diagnostic = _owner._diag(_owner.codec.ReasonCode.INPUT_STALE, _owner.codec.Stage.TARGET, run_id,
                               "no transaction archived by mvg-clear", sorted(tids & archived_tids)[:20], rel)
    run_reopens = _owner._run_reopen_transactions(root, family, run_id, state)
    if run_reopens:
        reasons.append("run_reopen_transactions")
        if diagnostic is None:
            diagnostic = _owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, run_id,
                               "no pending run reopen transactions", run_reopens[:20], rel)
    reopen_marker = _owner._match_reopen_marker(state, reopen_markers)
    if reopen_marker is not None:
        reasons.append("reopen_revoked")
        if diagnostic is None:
            if isinstance(reopen_marker.get("diagnostic"), dict):
                diagnostic = _owner.normalize_diagnostic(reopen_marker["diagnostic"], entity=run_id,
                                                  resume_ref=reopen_marker.get("resume_ref") or rel)
            else:
                code = (_owner.codec.ReasonCode.INPUT_STALE if reopen_marker.get("reason_code") == "input_stale"
                        else _owner.codec.ReasonCode.CONFLICT)
                diagnostic = _owner._diag(code, _owner.codec.Stage.TARGET, run_id, "no active reopen/revocation marker",
                                   {"path": reopen_marker.get("path"), "status": reopen_marker.get("status")},
                                   reopen_marker.get("resume_ref") or rel)
    return reasons, diagnostic
